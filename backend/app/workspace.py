"""فضای کاری پروژه: دسترسی (فقط کارفرما و فریلنسر منتخب)، اطلاعات و لغو پروژه."""

from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.avatars import avatar_url
from app.database import get_db
from app.dependencies import require_regular_user
from app.lifecycle import CANCELLABLE_STATUSES, WORKSPACE_STATUSES, sources_for
from app.models import Message, Project, Proposal, Review, User, UserProfile
from app.notifications import notify
from app.projects import get_owned_project
from app.ratings import rating_map, reviews_payload

router = APIRouter(tags=["Workspace"])


@dataclass
class Participation:
    project: Project
    proposal: Proposal
    role: str  # "client" یا "freelancer"
    client: User
    freelancer: User


def get_participation(db: Session, project_id: int, user: User) -> Participation:
    """فقط کارفرمای مالک و فریلنسر منتخب به فضای کاری دسترسی دارند؛ بقیه ۴۰۳ می‌گیرند."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    accepted = (
        db.query(Proposal)
        .filter(Proposal.project_id == project_id, Proposal.status == "Accepted")
        .first()
    )

    is_client = project.client_id == user.id
    is_freelancer = accepted is not None and accepted.freelancer_id == user.id

    if not (is_client or is_freelancer):
        raise HTTPException(
            status_code=403,
            detail="فقط کارفرمای پروژه و فریلنسر منتخب به فضای کاری دسترسی دارند.",
        )
    if accepted is None:
        raise HTTPException(status_code=400, detail="برای این پروژه هنوز پیشنهادی پذیرفته نشده است.")

    client = db.query(User).filter(User.id == project.client_id).first()
    freelancer = db.query(User).filter(User.id == accepted.freelancer_id).first()
    return Participation(project, accepted, "client" if is_client else "freelancer", client, freelancer)


def move_project(db: Session, project_id: int, target: str) -> bool:
    """تغییر وضعیت پروژه فقط مطابق چرخهٔ حیات (به‌صورت اتمیک؛ در صورت ناسازگاری False)."""
    changed = (
        db.query(Project)
        .filter(Project.id == project_id, Project.project_status.in_(sources_for(target)))
        .update({Project.project_status: target}, synchronize_session=False)
    )
    return changed == 1


def _user_card(db: Session, user: User, rating: dict) -> dict:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    return {
        "id": user.id,
        "name": user.name,
        "professional_title": profile.professional_title if profile else None,
        "location": profile.location if profile else None,
        "avatar_url": avatar_url(user.id, profile),
        "rating": rating,
    }


@router.get("/projects/{project_id}/workspace")
def get_workspace(
    project_id: int, user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    part = get_participation(db, project_id, user)
    project, status = part.project, part.project.project_status

    if status not in WORKSPACE_STATUSES and status != "Cancelled":
        raise HTTPException(status_code=400, detail="فضای کاری این پروژه در دسترس نیست.")

    ratings = rating_map(db, [part.client.id, part.freelancer.id])

    unread = (
        db.query(func.count(Message.id))
        .filter(
            Message.project_id == project_id,
            Message.sender_id != user.id,
            Message.read_at.is_(None),
        )
        .scalar()
    )

    reviews = db.query(Review).filter(Review.project_id == project_id).all()
    payloads = {r.id: p for r, p in zip(reviews, reviews_payload(db, reviews))}
    mine = next((payloads[r.id] for r in reviews if r.reviewer_id == user.id), None)
    theirs = next((payloads[r.id] for r in reviews if r.reviewer_id != user.id), None)

    is_client = part.role == "client"
    return {
        "project": {
            "id": project.id,
            "title": project.title,
            "description": project.description,
            "pricing_type": project.pricing_type,
            "status": status,
            "deadline": project.deadline,
            "created_at": project.created_at,
        },
        "client": _user_card(db, part.client, ratings[part.client.id]),
        "freelancer": _user_card(db, part.freelancer, ratings[part.freelancer.id]),
        "agreement": {
            "budget": part.proposal.budget,
            "estimated_duration_days": part.proposal.estimated_duration_days,
            "estimated_hours": part.proposal.estimated_hours,
        },
        "role": part.role,
        "unread_count": unread,
        "my_review": mine,
        "their_review": theirs,
        # عملیات مجاز برای این نقش و این وضعیت (کنترل نهایی در Backend است)
        "actions": {
            "can_message": status != "Cancelled",
            "can_deliver": (not is_client) and status in ("In Progress", "Revision Requested"),
            "can_review_delivery": is_client and status == "Submitted",
            "can_cancel": is_client and status in CANCELLABLE_STATUSES,
            "can_review": status == "Completed" and mine is None,
        },
    }


@router.post("/projects/{project_id}/cancel")
def cancel_project(
    project_id: int, user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    """لغو پروژه توسط کارفرمای مالک؛ فقط تا قبل از پذیرش پیشنهاد (پروژهٔ Open).

    بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل قابل لغو یا حذف نیست.
    """
    project = get_owned_project(db, project_id, user)

    if project.project_status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل قابل لغو یا حذف نیست.",
        )

    try:
        if not move_project(db, project.id, "Cancelled"):
            raise HTTPException(
                status_code=409,
                detail="وضعیت پروژه هم‌زمان تغییر کرد. صفحه را تازه کن و دوباره تلاش کن.",
            )

        # پیشنهادهای در انتظار با لغو پروژه رد می‌شوند
        pending = (
            db.query(Proposal)
            .filter(Proposal.project_id == project.id, Proposal.status == "Pending")
            .all()
        )
        db.query(Proposal).filter(
            Proposal.project_id == project.id, Proposal.status == "Pending"
        ).update({Proposal.status: "Rejected"}, synchronize_session=False)
        for proposal in pending:
            notify(
                db, proposal.freelancer_id, "project_cancelled",
                f"پروژهٔ «{project.title}» لغو شد.", f"project-details.html?id={project.id}",
            )

        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"message": "پروژه لغو شد.", "status": "Cancelled"}
