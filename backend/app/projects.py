from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, desc, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, is_admin, require_regular_user
from app.lifecycle import WORKSPACE_STATUSES
from app.models import (
    Category,
    Delivery,
    DeliveryFile,
    Message,
    Project,
    ProjectCategory,
    ProjectSkill,
    Proposal,
    Review,
    SavedProject,
    Skill,
    User,
    UserProfile,
)
from app.ratings import rating_map
from app.schemas import MAX_INT, ProjectSaveRequest

router = APIRouter(tags=["Projects"])

DESCRIPTION_EXCERPT_LENGTH = 300


# ---------- توابع کمکی ----------

def project_labels(db: Session, project_ids: list[int]):
    """دسته‌بندی‌ها و مهارت‌های چند پروژه را با دو کوئری (بدون N+1) برمی‌گرداند."""
    categories = defaultdict(list)
    skills = defaultdict(list)

    if not project_ids:
        return categories, skills

    category_rows = (
        db.query(ProjectCategory.project_id, Category.id, Category.title)
        .join(Category, Category.id == ProjectCategory.category_id)
        .filter(ProjectCategory.project_id.in_(project_ids))
        .order_by(Category.title)
        .all()
    )
    for project_id, category_id, title in category_rows:
        categories[project_id].append({"id": category_id, "title": title})

    skill_rows = (
        db.query(ProjectSkill.project_id, Skill.id, Skill.name)
        .join(Skill, Skill.id == ProjectSkill.skill_id)
        .filter(ProjectSkill.project_id.in_(project_ids))
        .order_by(Skill.name)
        .all()
    )
    for project_id, skill_id, name in skill_rows:
        skills[project_id].append({"id": skill_id, "name": name})

    return categories, skills


def proposal_count(db: Session, project_id: int) -> int:
    return db.query(Proposal).filter(Proposal.project_id == project_id).count()


def can_edit_project(project: Project, received_proposals: int) -> bool:
    """پیش‌نویس همیشه قابل ویرایش است؛ پروژهٔ Open فقط تا قبل از دریافت اولین پیشنهاد."""
    if project.project_status == "Draft":
        return True
    return project.project_status == "Open" and received_proposals == 0


def get_owned_project(db: Session, project_id: int, user: User) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    if project.client_id != user.id:
        raise HTTPException(status_code=403, detail="این پروژه متعلق به تو نیست.")

    return project


def _ensure_ids_exist(db: Session, model, ids: list[int], message: str) -> None:
    if ids and db.query(model).filter(model.id.in_(ids)).count() != len(ids):
        raise HTTPException(status_code=400, detail=message)


def _validate_links(db: Session, data: ProjectSaveRequest) -> None:
    _ensure_ids_exist(db, Category, data.category_ids, "دسته‌بندی انتخاب‌شده معتبر نیست.")
    _ensure_ids_exist(db, Skill, data.skill_ids, "مهارت انتخاب‌شده معتبر نیست.")


def _replace_links(db: Session, project_id: int, data: ProjectSaveRequest) -> None:
    db.query(ProjectCategory).filter(ProjectCategory.project_id == project_id).delete(
        synchronize_session=False
    )
    db.query(ProjectSkill).filter(ProjectSkill.project_id == project_id).delete(
        synchronize_session=False
    )

    for category_id in data.category_ids:
        db.add(ProjectCategory(project_id=project_id, category_id=category_id))
    for skill_id in data.skill_ids:
        db.add(ProjectSkill(project_id=project_id, skill_id=skill_id))


def _hours_for(data: ProjectSaveRequest) -> int | None:
    """ساعات تخمینی فقط برای پروژه‌های ساعتی ذخیره می‌شود."""
    return data.estimated_hours if data.pricing_type == "Hourly" else None


def _page_info(total: int, page: int, page_size: int) -> dict:
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


def _excerpt(text: str) -> str:
    if len(text) <= DESCRIPTION_EXCERPT_LENGTH:
        return text
    return text[:DESCRIPTION_EXCERPT_LENGTH].rstrip() + "…"


# ---------- فهرست پروژه‌ها (جست‌وجو، فیلتر و مرتب‌سازی پیشرفته) ----------

SortOption = Literal["newest", "cheapest", "expensive", "fewest_proposals", "most_proposals"]


def saved_project_ids(db: Session, user_id: int, project_ids: list[int]) -> set[int]:
    if not project_ids:
        return set()
    rows = (
        db.query(SavedProject.project_id)
        .filter(SavedProject.user_id == user_id, SavedProject.project_id.in_(project_ids))
        .all()
    )
    return {row[0] for row in rows}


@router.get("/projects")
def list_open_projects(
    search: str | None = Query(default=None, max_length=100),
    category_ids: list[int] = Query(default_factory=list),
    skill_ids: list[int] = Query(default_factory=list),
    pricing_type: Literal["Fixed Price", "Hourly"] | None = None,
    min_budget: int | None = Query(default=None, ge=0, le=MAX_INT),
    max_budget: int | None = Query(default=None, ge=0, le=MAX_INT),
    max_delivery_days: int | None = Query(default=None, ge=1, le=3650),
    min_hours: int | None = Query(default=None, ge=0, le=100_000),
    max_hours: int | None = Query(default=None, ge=0, le=100_000),
    sort: SortOption = "newest",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category_ids, skill_ids = category_ids[:50], skill_ids[:50]
    has_budget_filter = min_budget is not None or max_budget is not None

    # پروژه‌های Fixed Price (مبلغ کل) و Hourly (نرخ هر ساعت) قابل مقایسه نیستند
    if has_budget_filter and pricing_type is None:
        raise HTTPException(
            status_code=400,
            detail="برای فیلتر قیمت، ابتدا نوع پرداخت (قیمت ثابت یا ساعتی) را انتخاب کن.",
        )
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        raise HTTPException(
            status_code=400, detail="حداقل بودجه نمی‌تواند از حداکثر بودجه بیشتر باشد."
        )
    if min_hours is not None and max_hours is not None and min_hours > max_hours:
        raise HTTPException(
            status_code=400, detail="حداقل ساعات نمی‌تواند از حداکثر ساعات بیشتر باشد."
        )

    # تعداد پیشنهادهای فعال (پیشنهاد پس‌گرفته‌شده شمرده نمی‌شود)
    proposal_total = (
        db.query(func.count(Proposal.id))
        .filter(Proposal.project_id == Project.id, Proposal.status != "Withdrawn")
        .correlate(Project)
        .scalar_subquery()
    )

    query = (
        db.query(Project, User.name, proposal_total.label("proposal_count"))
        .join(User, Project.client_id == User.id)
        .filter(Project.project_status == "Open", User.account_status == "Active")
    )

    # همهٔ مقدارها پارامتری هستند (SQLAlchemy)؛ هیچ رشته‌ای به SQL چسبانده نمی‌شود
    term = (search or "").strip()
    if term:
        query = query.filter(
            Project.title.icontains(term, autoescape=True)
            | Project.description.icontains(term, autoescape=True)
        )

    if category_ids:
        query = query.filter(
            db.query(ProjectCategory)
            .filter(
                ProjectCategory.project_id == Project.id,
                ProjectCategory.category_id.in_(category_ids),
            )
            .exists()
        )

    if skill_ids:
        query = query.filter(
            db.query(ProjectSkill)
            .filter(
                ProjectSkill.project_id == Project.id,
                ProjectSkill.skill_id.in_(skill_ids),
            )
            .exists()
        )

    if pricing_type is not None:
        query = query.filter(Project.pricing_type == pricing_type)
        if min_budget is not None:
            query = query.filter(Project.budget >= min_budget)
        if max_budget is not None:
            query = query.filter(Project.budget <= max_budget)

    # زمان تحویل: مهلت پروژه از امروز تا N روز آینده باشد
    if max_delivery_days is not None:
        today = date.today()
        query = query.filter(
            Project.deadline.is_not(None),
            Project.deadline >= today,
            Project.deadline <= today + timedelta(days=max_delivery_days),
        )

    # ساعات تخمینی فقط برای پروژه‌های ساعتی اعمال می‌شود
    if pricing_type == "Hourly" and (min_hours is not None or max_hours is not None):
        query = query.filter(Project.estimated_hours.is_not(None))
        if min_hours is not None:
            query = query.filter(Project.estimated_hours >= min_hours)
        if max_hours is not None:
            query = query.filter(Project.estimated_hours <= max_hours)

    # مرتب‌سازی قیمت: اگر نوع پرداخت مشخص نباشد، ابتدا بر اساس نوع پرداخت دسته‌بندی می‌شود
    # (Fixed Price قبل از Hourly) تا مبلغ کل با نرخ ساعتی مقایسه نشود.
    newest = [desc(Project.created_at), desc(Project.id)]
    orderings = {
        "newest": newest,
        "cheapest": [Project.pricing_type.asc(), Project.budget.asc(), *newest],
        "expensive": [Project.pricing_type.asc(), Project.budget.desc(), *newest],
        "fewest_proposals": [proposal_total.asc(), *newest],
        "most_proposals": [proposal_total.desc(), *newest],
    }

    total = (
        query.order_by(None).with_entities(func.count(Project.id)).scalar() or 0
    )
    rows = (
        query.order_by(*orderings[sort])
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    project_ids = [project.id for project, _, _ in rows]
    categories, skills = project_labels(db, project_ids)
    saved_ids = saved_project_ids(db, user.id, project_ids)

    # برای پروژه‌های خودِ کاربر: تعداد کل پیشنهادها (برای تعیین امکان ویرایش)
    owned_ids = [project.id for project, _, _ in rows if project.client_id == user.id]
    received_by_project = {}
    if owned_ids:
        received_by_project = dict(
            db.query(Proposal.project_id, func.count(Proposal.id))
            .filter(Proposal.project_id.in_(owned_ids))
            .group_by(Proposal.project_id)
            .all()
        )

    items = [
        {
            "id": project.id,
            "title": project.title,
            "description": _excerpt(project.description),
            "budget": project.budget,
            "pricing_type": project.pricing_type,
            "estimated_hours": project.estimated_hours,
            "created_at": project.created_at,
            "deadline": project.deadline,
            "client_name": client_name,
            "proposal_count": count,
            "categories": categories[project.id],
            "skills": skills[project.id],
            "is_owner": project.client_id == user.id,
            "can_edit": project.client_id == user.id
            and can_edit_project(project, received_by_project.get(project.id, 0)),
            "can_delete": project.client_id == user.id,
            "is_saved": project.id in saved_ids,
        }
        for project, client_name, count in rows
    ]

    return {"items": items, **_page_info(total, page, page_size)}


@router.get("/projects/suggestions")
def project_suggestions(
    q: str = Query(min_length=1, max_length=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """پیشنهاد خودکار برای نوار جست‌وجو: عنوان پروژه‌های بازِ مشابه (اول عنوان‌هایی که با عبارت شروع می‌شوند)."""
    term = q.strip()
    if not term:
        return {"items": []}

    starts_with = case((Project.title.istartswith(term, autoescape=True), 0), else_=1)
    rows = (
        db.query(Project.id, Project.title)
        .join(User, User.id == Project.client_id)
        .filter(
            Project.project_status == "Open",
            User.account_status == "Active",
            Project.title.icontains(term, autoescape=True),
        )
        .order_by(starts_with, desc(Project.created_at), desc(Project.id))
        .limit(6)
        .all()
    )
    return {"items": [{"id": row.id, "title": row.title} for row in rows]}


# ---------- پروژه‌های من (کارفرما) ----------

@router.get("/my-projects")
def list_my_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    received = (
        db.query(func.count(Proposal.id))
        .filter(Proposal.project_id == Project.id)
        .correlate(Project)
        .scalar_subquery()
    )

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

    query = db.query(Project, received.label("proposal_count"), unread.label("unread_messages")).filter(
        Project.client_id == user.id
    )

    total = query.count()
    rows = (
        query.order_by(desc(Project.created_at), desc(Project.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [
        {
            "id": project.id,
            "title": project.title,
            "description": _excerpt(project.description),
            "budget": project.budget,
            "pricing_type": project.pricing_type,
            "status": project.project_status,
            "created_at": project.created_at,
            "deadline": project.deadline,
            "proposal_count": count,
            "can_edit": can_edit_project(project, count),
            "has_workspace": project.project_status in WORKSPACE_STATUSES,
            "unread_messages": unread_count,
        }
        for project, count, unread_count in rows
    ]

    return {"items": items, **_page_info(total, page, page_size)}


# ---------- ایجاد، ویرایش و انتشار ----------

@router.post("/projects", status_code=201)
def create_project(
    data: ProjectSaveRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    _validate_links(db, data)

    project = Project(
        title=data.title,
        description=data.description,
        budget=data.budget,
        client_id=user.id,
        pricing_type=data.pricing_type,
        project_status=data.status,
        deadline=data.deadline,
        estimated_hours=_hours_for(data),
    )

    db.add(project)
    db.flush()
    _replace_links(db, project.id, data)
    db.commit()

    return {
        "message": (
            "پروژه منتشر شد."
            if data.status == "Open"
            else "پروژه به‌صورت پیش‌نویس ذخیره شد."
        ),
        "project": {"id": project.id, "status": project.project_status},
    }


@router.put("/projects/{project_id}")
def update_project(
    project_id: int,
    data: ProjectSaveRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    project = get_owned_project(db, project_id, user)

    if not can_edit_project(project, proposal_count(db, project.id)):
        if project.project_status == "Open":
            detail = "بعد از دریافت پیشنهاد، ویرایش پروژه ممکن نیست."
        else:
            detail = "پروژه در وضعیت فعلی قابل ویرایش نیست."
        raise HTTPException(status_code=400, detail=detail)

    if project.project_status == "Open" and data.status == "Draft":
        raise HTTPException(
            status_code=400, detail="پروژهٔ منتشرشده را نمی‌شود به پیش‌نویس برگرداند."
        )

    _validate_links(db, data)

    project.title = data.title
    project.description = data.description
    project.budget = data.budget
    project.pricing_type = data.pricing_type
    project.deadline = data.deadline
    project.estimated_hours = _hours_for(data)
    project.project_status = data.status  # Draft → Open یعنی انتشار

    _replace_links(db, project.id, data)
    db.commit()

    return {
        "message": "تغییرات ذخیره شد.",
        "project": {"id": project.id, "status": project.project_status},
    }


@router.patch("/projects/{project_id}/publish")
def publish_project(
    project_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    project = get_owned_project(db, project_id, user)

    if project.project_status != "Draft":
        raise HTTPException(status_code=400, detail="فقط پیش‌نویس قابل انتشار است.")

    has_category = (
        db.query(ProjectCategory).filter(ProjectCategory.project_id == project.id).first()
    )
    has_skill = db.query(ProjectSkill).filter(ProjectSkill.project_id == project.id).first()

    if not (has_category and has_skill):
        raise HTTPException(
            status_code=400,
            detail="قبل از انتشار، پروژه را ویرایش کن و حداقل یک دسته‌بندی و یک مهارت انتخاب کن.",
        )

    project.project_status = "Open"
    db.commit()

    return {
        "message": "پروژه منتشر شد.",
        "project": {"id": project.id, "status": project.project_status},
    }


def delete_project_cascade(
    db: Session,
    project_id: int,
    allowed_statuses: list[str] | None = None,
    owner_id: int | None = None,
) -> list[str]:
    """پروژه و وابسته‌هایش (پیشنهادها، ذخیره‌شده‌ها، دسته‌بندی‌ها، مهارت‌ها) را در یک تراکنش حذف می‌کند.

    آخرین مرحله شرط وضعیت/مالک را دوباره چک می‌کند تا اگر هم‌زمان پیشنهادی پذیرفته شد،
    حذف انجام نشود و همه‌چیز برگردد. نام فایل‌های تحویل‌ها را (برای پاک کردن از دیسک بعد از موفقیت) برمی‌گرداند.
    """
    stored_names: list[str] = []
    try:
        delivery_ids = [row[0] for row in db.query(Delivery.id).filter(Delivery.project_id == project_id)]
        if delivery_ids:
            stored_names = [
                f.stored_name
                for f in db.query(DeliveryFile).filter(DeliveryFile.delivery_id.in_(delivery_ids))
            ]
            db.query(DeliveryFile).filter(DeliveryFile.delivery_id.in_(delivery_ids)).delete(
                synchronize_session=False
            )
            db.query(Delivery).filter(Delivery.project_id == project_id).delete(
                synchronize_session=False
            )
        db.query(Message).filter(Message.project_id == project_id).delete(synchronize_session=False)
        db.query(Review).filter(Review.project_id == project_id).delete(synchronize_session=False)

        db.query(Proposal).filter(Proposal.project_id == project_id).delete(
            synchronize_session=False
        )
        db.query(SavedProject).filter(SavedProject.project_id == project_id).delete(
            synchronize_session=False
        )
        db.query(ProjectCategory).filter(ProjectCategory.project_id == project_id).delete(
            synchronize_session=False
        )
        db.query(ProjectSkill).filter(ProjectSkill.project_id == project_id).delete(
            synchronize_session=False
        )

        query = db.query(Project).filter(Project.id == project_id)
        if owner_id is not None:
            query = query.filter(Project.client_id == owner_id)
        if allowed_statuses:
            query = query.filter(Project.project_status.in_(allowed_statuses))

        if query.delete(synchronize_session=False) != 1:
            raise HTTPException(
                status_code=409,
                detail="وضعیت پروژه هم‌زمان تغییر کرد. صفحه را تازه کن و دوباره تلاش کن.",
            )

        db.commit()
    except Exception:
        db.rollback()
        raise

    return stored_names


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """حذف پروژه توسط مالک (فقط Draft یا Open؛ پروژهٔ در حال انجام یا تمام‌شده حذف نمی‌شود)."""
    project = get_owned_project(db, project_id, user)

    if project.project_status not in ("Draft", "Open"):
        raise HTTPException(
            status_code=400,
            detail="بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل قابل حذف یا لغو نیست.",
        )

    # پروژه‌ای که پیشنهادش پذیرفته شده، تا زمان تکمیل حذف نمی‌شود
    has_accepted = (
        db.query(Proposal.id)
        .filter(Proposal.project_id == project.id, Proposal.status == "Accepted")
        .first()
    )
    if has_accepted:
        raise HTTPException(
            status_code=400,
            detail="بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل قابل حذف یا لغو نیست.",
        )

    delete_project_cascade(
        db, project.id, allowed_statuses=["Draft", "Open"], owner_id=user.id
    )
    return {"message": "پروژه حذف شد."}


# ---------- جزئیات پروژه ----------

@router.get("/projects/{project_id}")
def get_project_details(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    my_proposal = (
        db.query(Proposal)
        .filter(Proposal.project_id == project.id, Proposal.freelancer_id == user.id)
        .first()
    )
    is_owner = project.client_id == user.id

    # پروژهٔ غیر Open فقط برای صاحب پروژه یا فریلنسری که پیشنهاد داده نمایش داده می‌شود
    viewer_is_admin = is_admin(db, user.id)
    if (
        project.project_status != "Open"
        and not is_owner
        and my_proposal is None
        and not viewer_is_admin
    ):
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    client = db.query(User).filter(User.id == project.client_id).first()
    client_profile = (
        db.query(UserProfile).filter(UserProfile.user_id == project.client_id).first()
    )
    categories, skills = project_labels(db, [project.id])

    received = proposal_count(db, project.id) if is_owner else None

    accepted_freelancer_id = (
        db.query(Proposal.freelancer_id)
        .filter(Proposal.project_id == project.id, Proposal.status == "Accepted")
        .scalar()
    )
    can_open_workspace = (
        accepted_freelancer_id is not None
        and (is_owner or accepted_freelancer_id == user.id)
        and project.project_status in WORKSPACE_STATUSES
    )
    client_rating = rating_map(db, [client.id])[client.id]

    return {
        "id": project.id,
        "title": project.title,
        "description": project.description,
        "budget": project.budget,
        "pricing_type": project.pricing_type,
        "status": project.project_status,
        "created_at": project.created_at,
        "deadline": project.deadline,
        "estimated_hours": project.estimated_hours,
        "client": {
            "id": client.id,
            "name": client.name,
            "professional_title": client_profile.professional_title if client_profile else None,
            "location": client_profile.location if client_profile else None,
            "rating": client_rating,
        },
        "categories": categories[project.id],
        "skills": skills[project.id],
        "is_owner": is_owner,
        "can_open_workspace": can_open_workspace,
        "proposal_count": received,
        "can_edit": is_owner and can_edit_project(project, received),
        "is_saved": project.id in saved_project_ids(db, user.id, [project.id]),
        "can_save": (
            project.project_status == "Open"
            and not is_owner
            and not viewer_is_admin
        ),
        "can_propose": (
            project.project_status == "Open"
            and not is_owner
            and my_proposal is None
            and not viewer_is_admin
        ),
        "my_proposal": (
            {
                "id": my_proposal.id,
                "cover_letter": my_proposal.cover_letter,
                "budget": my_proposal.budget,
                "estimated_duration_days": my_proposal.estimated_duration_days,
                "estimated_hours": my_proposal.estimated_hours,
                "status": my_proposal.status,
                "created_at": my_proposal.created_at,
            }
            if my_proposal
            else None
        ),
    }
