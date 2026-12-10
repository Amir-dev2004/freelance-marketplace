from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.avatars import avatar_url
from app.database import get_db
from app.dependencies import require_regular_user
from app.lifecycle import WORKSPACE_STATUSES
from app.models import Message, Project, Proposal, Skill, User, UserProfile, UserSkill
from app.notifications import notify
from app.ratings import rating_map
from app.projects import get_owned_project
from app.schemas import ProposalCreateRequest

router = APIRouter(tags=["Proposals"])


# ---------- توابع کمکی ----------

def _get_proposal_and_project(db: Session, proposal_id: int):
    proposal = db.query(Proposal).filter(Proposal.id == proposal_id).first()

    if not proposal:
        raise HTTPException(status_code=404, detail="پیشنهاد پیدا نشد.")

    project = db.query(Project).filter(Project.id == proposal.project_id).first()
    return proposal, project


def _get_proposal_for_owner(db: Session, proposal_id: int, user: User):
    """فقط مالک پروژه اجازهٔ بررسی و تغییر وضعیت پیشنهادها را دارد."""
    proposal, project = _get_proposal_and_project(db, proposal_id)

    if project.client_id != user.id:
        raise HTTPException(
            status_code=403, detail="فقط مالک پروژه می‌تواند پیشنهادها را بررسی کند."
        )

    return proposal, project


def _change_status(
    db: Session, proposal_id: int, allowed_from: str, new_status: str, message: str
) -> None:
    """تغییر وضعیت به‌صورت اتمیک: فقط اگر هنوز در وضعیت مجاز باشد انجام می‌شود."""
    changed = (
        db.query(Proposal)
        .filter(Proposal.id == proposal_id, Proposal.status == allowed_from)
        .update({Proposal.status: new_status}, synchronize_session=False)
    )

    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail=message)

    db.commit()


# ---------- ارسال پیشنهاد ----------

@router.post("/projects/{project_id}/proposals", status_code=201)
def create_proposal(
    project_id: int,
    data: ProposalCreateRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    if project.client_id == user.id:
        raise HTTPException(
            status_code=400, detail="برای پروژهٔ خودت نمی‌توانی پیشنهاد بفرستی."
        )

    if project.project_status != "Open":
        raise HTTPException(
            status_code=400, detail="فقط برای پروژه‌های باز می‌شود پیشنهاد فرستاد."
        )

    # پیشنهاد انصراف‌داده‌شده هم سابقهٔ ثبت پیشنهاد است
    already_sent = (
        db.query(Proposal.id)
        .filter(Proposal.project_id == project_id, Proposal.freelancer_id == user.id)
        .first()
    )
    if already_sent:
        raise HTTPException(
            status_code=409, detail="قبلاً برای این پروژه پیشنهاد فرستاده‌ای."
        )

    proposal = Proposal(
        project_id=project_id,
        freelancer_id=user.id,
        cover_letter=data.cover_letter,
        budget=data.budget,
        estimated_duration_days=data.estimated_duration_days,
        # تعداد ساعت فقط برای پروژه‌های ساعتی معنا دارد
        estimated_hours=data.estimated_hours if project.pricing_type == "Hourly" else None,
        status="Pending",
    )

    try:
        db.add(proposal)
        notify(
            db, project.client_id, "proposal",
            f"پیشنهاد جدیدی برای پروژهٔ «{project.title}» ثبت شد.",
            f"project-proposals.html?id={project_id}",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="قبلاً برای این پروژه پیشنهاد فرستاده‌ای."
        )

    return {
        "message": "پیشنهاد شما ثبت شد.",
        "proposal": {"id": proposal.id, "status": proposal.status},
    }


# ---------- پیشنهادهای من (فریلنسر) ----------

@router.get("/my-proposals")
def list_my_proposals(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    unread = (
        db.query(func.count(Message.id))
        .filter(
            Message.project_id == Project.id,
            Message.sender_id != user.id,
            Message.read_at.is_(None),
        )
        .correlate(Project)
        .scalar_subquery()
    )

    query = (
        db.query(Proposal, Project, unread.label("unread_messages"))
        .join(Project, Proposal.project_id == Project.id)
        .filter(Proposal.freelancer_id == user.id)
    )

    total = query.count()
    rows = (
        query.order_by(desc(Proposal.created_at), desc(Proposal.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [
        {
            "id": proposal.id,
            "project": {
                "id": project.id,
                "title": project.title,
                "pricing_type": project.pricing_type,
                "status": project.project_status,
            },
            "budget": proposal.budget,
            "estimated_duration_days": proposal.estimated_duration_days,
            "estimated_hours": proposal.estimated_hours,
            "status": proposal.status,
            "created_at": proposal.created_at,
            "has_workspace": proposal.status == "Accepted"
            and project.project_status in WORKSPACE_STATUSES,
            "unread_messages": unread_count,
        }
        for proposal, project, unread_count in rows
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


@router.patch("/proposals/{proposal_id}/withdraw")
def withdraw_proposal(
    proposal_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    proposal, _ = _get_proposal_and_project(db, proposal_id)

    if proposal.freelancer_id != user.id:
        raise HTTPException(status_code=403, detail="این پیشنهاد متعلق به تو نیست.")

    _change_status(
        db,
        proposal_id,
        allowed_from="Pending",
        new_status="Withdrawn",
        message="فقط پیشنهادِ در انتظار بررسی قابل انصراف است.",
    )

    return {"message": "پیشنهاد پس گرفته شد.", "status": "Withdrawn"}


# ---------- بررسی پیشنهادهای دریافتی (کارفرما) ----------

@router.get("/projects/{project_id}/proposals")
def list_project_proposals(
    project_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    project = get_owned_project(db, project_id, user)

    rows = (
        db.query(Proposal, User, UserProfile)
        .join(User, Proposal.freelancer_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(Proposal.project_id == project_id)
        .order_by(desc(Proposal.created_at), desc(Proposal.id))
        .all()
    )

    # مهارت‌های همهٔ فریلنسرها با یک کوئری
    skills_by_user = defaultdict(list)
    freelancer_ids = [freelancer.id for _, freelancer, _ in rows]
    if freelancer_ids:
        skill_rows = (
            db.query(UserSkill.user_id, Skill.name)
            .join(Skill, Skill.id == UserSkill.skill_id)
            .filter(UserSkill.user_id.in_(freelancer_ids))
            .order_by(Skill.name)
            .all()
        )
        for freelancer_id, skill_name in skill_rows:
            skills_by_user[freelancer_id].append(skill_name)

    ratings = rating_map(db, freelancer_ids)

    items = [
        {
            "id": proposal.id,
            "cover_letter": proposal.cover_letter,
            "budget": proposal.budget,
            "estimated_duration_days": proposal.estimated_duration_days,
            "estimated_hours": proposal.estimated_hours,
            "status": proposal.status,
            "created_at": proposal.created_at,
            "freelancer": {
                "id": freelancer.id,
                "name": freelancer.name,
                "professional_title": profile.professional_title if profile else None,
                "bio": profile.bio if profile else None,
                "location": profile.location if profile else None,
                "skills": skills_by_user[freelancer.id],
                "rating": ratings[freelancer.id],
                "avatar_url": avatar_url(freelancer.id, profile),
            },
        }
        for proposal, freelancer, profile in rows
    ]

    return {
        "project": {
            "id": project.id,
            "title": project.title,
            "status": project.project_status,
            "pricing_type": project.pricing_type,
            "budget": project.budget,
        },
        "total": len(items),
        "items": items,
    }


@router.patch("/proposals/{proposal_id}/accept")
def accept_proposal(
    proposal_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    proposal, project = _get_proposal_for_owner(db, proposal_id, user)

    if proposal.status != "Pending":
        raise HTTPException(
            status_code=400, detail="فقط پیشنهادِ در انتظار بررسی قابل پذیرش است."
        )

    if project.project_status != "Open":
        raise HTTPException(status_code=400, detail="این پروژه دیگر باز نیست.")

    # همهٔ تغییرات در یک تراکنش انجام می‌شود (یا همه اعمال می‌شوند یا هیچ‌کدام).
    # هر مرحله شرط وضعیت را در خود UPDATE چک می‌کند تا دو پذیرشِ هم‌زمان
    # نتوانند هم‌زمان موفق شوند.
    try:
        project_updated = (
            db.query(Project)
            .filter(Project.id == project.id, Project.project_status == "Open")
            .update({Project.project_status: "In Progress"}, synchronize_session=False)
        )
        proposal_updated = (
            db.query(Proposal)
            .filter(Proposal.id == proposal.id, Proposal.status == "Pending")
            .update({Proposal.status: "Accepted"}, synchronize_session=False)
        )

        if project_updated != 1 or proposal_updated != 1:
            raise HTTPException(
                status_code=409,
                detail="وضعیت پروژه یا پیشنهاد هم‌زمان تغییر کرد. صفحه را تازه کن و دوباره تلاش کن.",
            )

        other_pending = [
            row[0]
            for row in db.query(Proposal.freelancer_id).filter(
                Proposal.project_id == project.id,
                Proposal.id != proposal.id,
                Proposal.status == "Pending",
            )
        ]
        (
            db.query(Proposal)
            .filter(
                Proposal.project_id == project.id,
                Proposal.id != proposal.id,
                Proposal.status == "Pending",
            )
            .update({Proposal.status: "Rejected"}, synchronize_session=False)
        )

        notify(
            db, proposal.freelancer_id, "proposal_accepted",
            f"پیشنهاد تو برای پروژهٔ «{project.title}» پذیرفته شد. فضای کاری پروژه آماده است.",
            f"workspace.html?id={project.id}",
        )
        for freelancer_id in other_pending:
            notify(
                db, freelancer_id, "proposal_rejected",
                f"پیشنهاد تو برای پروژهٔ «{project.title}» رد شد.",
                f"project-details.html?id={project.id}",
            )

        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "پیشنهاد پذیرفته شد و پروژه در حال انجام است.",
        "proposal_status": "Accepted",
        "project_status": "In Progress",
    }


@router.patch("/proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    proposal, project = _get_proposal_for_owner(db, proposal_id, user)

    _change_status(
        db,
        proposal_id,
        allowed_from="Pending",
        new_status="Rejected",
        message="فقط پیشنهادِ در انتظار بررسی قابل رد کردن است.",
    )

    notify(
        db, proposal.freelancer_id, "proposal_rejected",
        f"پیشنهاد تو برای پروژهٔ «{project.title}» رد شد.",
        f"project-details.html?id={project.id}",
    )
    db.commit()

    return {"message": "پیشنهاد رد شد.", "proposal_status": "Rejected"}
