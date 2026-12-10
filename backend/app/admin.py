"""پنل مدیریت (فقط Admin): کاربران، پروژه‌ها، دسته‌بندی‌ها و مهارت‌ها."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import is_admin, require_admin
from app.models import (
    AdminAccount,
    Category,
    Project,
    ProjectCategory,
    ProjectSkill,
    Proposal,
    Skill,
    User,
    UserSkill,
)
from app.projects import delete_project_cascade
from app.uploads import delete_file
from app.schemas import CatalogNameRequest
from app.sessions import revoke_user_sessions

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


def _page_info(total: int, page: int, page_size: int) -> dict:
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


# =====================================================================
# مدیریت کاربران
# =====================================================================

@router.get("/users")
def list_users(
    search: str | None = Query(default=None, max_length=100),
    status: Literal["Active", "Blocked"] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    project_count = (
        db.query(func.count(Project.id))
        .filter(Project.client_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    proposal_count = (
        db.query(func.count(Proposal.id))
        .filter(Proposal.freelancer_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )

    query = db.query(User, project_count.label("project_count"), proposal_count.label("proposal_count"))

    term = (search or "").strip()
    if term:
        query = query.filter(
            User.name.icontains(term, autoescape=True) | User.email.icontains(term, autoescape=True)
        )
    if status:
        query = query.filter(User.account_status == status)

    total = query.order_by(None).with_entities(func.count(User.id)).scalar() or 0
    rows = (
        query.order_by(desc(User.created_at), desc(User.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    admin_ids = {
        row[0]
        for row in db.query(AdminAccount.user_id)
        .filter(AdminAccount.user_id.in_([user.id for user, _, _ in rows] or [0]))
        .all()
    }

    items = [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "account_status": user.account_status,
            "created_at": user.created_at,
            "is_admin": user.id in admin_ids,
            "project_count": projects,
            "proposal_count": proposals,
        }
        for user, projects, proposals in rows
    ]

    return {"items": items, **_page_info(total, page, page_size)}


def _set_account_status(db: Session, admin: User, user_id: int, new_status: str) -> dict:
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    if target.id == admin.id or is_admin(db, target.id):
        raise HTTPException(status_code=400, detail="وضعیت حساب مدیر را نمی‌شود تغییر داد.")

    target.account_status = new_status
    if new_status == "Blocked":
        revoke_user_sessions(db, target.id)  # کاربر مسدودشده از همین لحظه وارد نیست
    db.commit()
    return {"id": target.id, "account_status": target.account_status}


@router.patch("/users/{user_id}/block")
def block_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """مسدود کردن کاربر: از همین لحظه نمی‌تواند وارد شود و نشست‌های فعالش هم باطل می‌شود."""
    result = _set_account_status(db, admin, user_id, "Blocked")
    return {"message": "کاربر مسدود شد.", **result}


@router.patch("/users/{user_id}/unblock")
def unblock_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    result = _set_account_status(db, admin, user_id, "Active")
    return {"message": "مسدودیت کاربر برداشته شد.", **result}


# =====================================================================
# مدیریت پروژه‌ها
# =====================================================================

@router.get("/projects")
def list_projects(
    search: str | None = Query(default=None, max_length=100),
    status: Literal[
        "Draft", "Open", "In Progress", "Submitted", "Revision Requested", "Completed", "Cancelled"
    ] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    proposal_count = (
        db.query(func.count(Proposal.id))
        .filter(Proposal.project_id == Project.id)
        .correlate(Project)
        .scalar_subquery()
    )

    query = db.query(Project, User, proposal_count.label("proposal_count")).join(
        User, User.id == Project.client_id
    )

    term = (search or "").strip()
    if term:
        query = query.filter(
            Project.title.icontains(term, autoescape=True) | User.name.icontains(term, autoescape=True)
        )
    if status:
        query = query.filter(Project.project_status == status)

    total = query.order_by(None).with_entities(func.count(Project.id)).scalar() or 0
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
            "status": project.project_status,
            "pricing_type": project.pricing_type,
            "budget": project.budget,
            "created_at": project.created_at,
            "proposal_count": count,
            "client": {"id": client.id, "name": client.name, "account_status": client.account_status},
        }
        for project, client, count in rows
    ]

    return {"items": items, **_page_info(total, page, page_size)}


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    """حذف پروژه توسط مدیر (در هر وضعیتی؛ پیشنهادها و ذخیره‌شده‌های آن هم حذف می‌شوند)."""
    if not db.query(Project.id).filter(Project.id == project_id).first():
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    stored_names = delete_project_cascade(db, project_id)
    for name in stored_names:  # فایل‌های تحویل‌ها بعد از موفقیت حذف رکورد پاک می‌شوند
        delete_file("deliveries", name)
    return {"message": "پروژه حذف شد."}


# =====================================================================
# مدیریت دسته‌بندی‌ها و مهارت‌ها (یک منطق مشترک برای هر دو)
# =====================================================================

def _count_by(db: Session, fk_column, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = (
        db.query(fk_column, func.count())
        .filter(fk_column.in_(ids))
        .group_by(fk_column)
        .all()
    )
    return dict(rows)


def _build_catalog_routes(
    *, path: str, model, name_attr: str, singular: str, project_link, project_fk, user_link=None, user_fk=None
):
    name_column = getattr(model, name_attr)

    def usage(db: Session, ids: list[int]) -> dict[int, dict]:
        projects = _count_by(db, project_fk, ids)
        users = _count_by(db, user_fk, ids) if user_link else {}
        return {i: {"projects": projects.get(i, 0), "users": users.get(i, 0)} for i in ids}

    def serialize(db: Session, rows: list) -> list[dict]:
        counts = usage(db, [row.id for row in rows])
        return [
            {"id": row.id, "name": getattr(row, name_attr), "usage_projects": counts[row.id]["projects"],
             "usage_users": counts[row.id]["users"]}
            for row in rows
        ]

    def duplicate_exists(db: Session, name: str, exclude_id: int | None = None) -> bool:
        query = db.query(model.id).filter(func.lower(name_column) == name.lower())
        if exclude_id is not None:
            query = query.filter(model.id != exclude_id)
        return query.first() is not None

    def get_or_404(db: Session, item_id: int):
        row = db.query(model).filter(model.id == item_id).first()
        if not row:
            raise HTTPException(status_code=404, detail=f"{singular} پیدا نشد.")
        return row

    duplicate_message = f"{singular} با این نام از قبل وجود دارد."

    @router.get(f"/{path}", name=f"admin_list_{path}")
    def list_items(db: Session = Depends(get_db)):
        rows = db.query(model).order_by(name_column).all()
        return {"items": serialize(db, rows)}

    @router.post(f"/{path}", status_code=201, name=f"admin_create_{path}")
    def create_item(data: CatalogNameRequest, db: Session = Depends(get_db)):
        if duplicate_exists(db, data.name):
            raise HTTPException(status_code=409, detail=duplicate_message)
        row = model(**{name_attr: data.name})
        try:
            db.add(row)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail=duplicate_message)
        return {"message": f"{singular} اضافه شد.", "item": serialize(db, [row])[0]}

    @router.put(f"/{path}/{{item_id}}", name=f"admin_update_{path}")
    def update_item(item_id: int, data: CatalogNameRequest, db: Session = Depends(get_db)):
        row = get_or_404(db, item_id)
        if duplicate_exists(db, data.name, exclude_id=row.id):
            raise HTTPException(status_code=409, detail=duplicate_message)
        setattr(row, name_attr, data.name)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail=duplicate_message)
        return {"message": f"{singular} ویرایش شد.", "item": serialize(db, [row])[0]}

    @router.delete(f"/{path}/{{item_id}}", name=f"admin_delete_{path}")
    def delete_item(item_id: int, force: bool = False, db: Session = Depends(get_db)):
        row = get_or_404(db, item_id)
        used = usage(db, [row.id])[row.id]

        # مورد در حال استفاده فقط با تأیید صریح (force) حذف می‌شود و از پروژه‌ها/کاربران برداشته می‌شود
        if (used["projects"] or used["users"]) and not force:
            raise HTTPException(
                status_code=409,
                detail=f"این {singular} در {used['projects']} پروژه و {used['users']} پروفایل استفاده شده است.",
            )

        try:
            db.query(project_link).filter(project_fk == row.id).delete(synchronize_session=False)
            if user_link:
                db.query(user_link).filter(user_fk == row.id).delete(synchronize_session=False)
            db.delete(row)
            db.commit()
        except Exception:
            db.rollback()
            raise

        return {"message": f"{singular} حذف شد."}


_build_catalog_routes(
    path="categories", model=Category, name_attr="title", singular="دسته‌بندی",
    project_link=ProjectCategory, project_fk=ProjectCategory.category_id,
)
_build_catalog_routes(
    path="skills", model=Skill, name_attr="name", singular="مهارت",
    project_link=ProjectSkill, project_fk=ProjectSkill.skill_id,
    user_link=UserSkill, user_fk=UserSkill.skill_id,
)
