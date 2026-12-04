from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_regular_user
from app.models import Project, SavedProject, User
from app.projects import _excerpt, _page_info, project_labels

router = APIRouter(tags=["Saved Projects"])


def _get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")
    return project


@router.get("/saved-projects")
def list_saved_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    # هر کاربر فقط فهرست خودش را می‌بیند. پیش‌نویس‌ها (غیرقابل‌نمایش) در فهرست نمی‌آیند.
    query = (
        db.query(SavedProject, Project, User.name)
        .join(Project, Project.id == SavedProject.project_id)
        .join(User, User.id == Project.client_id)
        .filter(SavedProject.user_id == user.id, Project.project_status != "Draft")
    )

    total = query.order_by(None).with_entities(func.count(SavedProject.user_id)).scalar() or 0
    rows = (
        query.order_by(desc(SavedProject.created_at), desc(Project.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    categories, skills = project_labels(db, [project.id for _, project, _ in rows])

    items = [
        {
            "id": project.id,
            "title": project.title,
            "description": _excerpt(project.description),
            "budget": project.budget,
            "pricing_type": project.pricing_type,
            "status": project.project_status,
            "deadline": project.deadline,
            "estimated_hours": project.estimated_hours,
            "client_name": client_name,
            "categories": categories[project.id],
            "skills": skills[project.id],
            "saved_at": saved.created_at,
            "is_available": project.project_status == "Open",
        }
        for saved, project, client_name in rows
    ]

    return {"items": items, **_page_info(total, page, page_size)}


@router.post("/projects/{project_id}/save")
def save_project(
    project_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)

    if project.client_id == user.id:
        raise HTTPException(status_code=400, detail="پروژهٔ خودت را نمی‌شود ذخیره کرد.")
    if project.project_status != "Open":
        raise HTTPException(status_code=400, detail="فقط پروژه‌های باز را می‌شود ذخیره کرد.")

    already_saved = (
        db.query(SavedProject)
        .filter(SavedProject.user_id == user.id, SavedProject.project_id == project_id)
        .first()
    )

    if already_saved is None:
        try:
            db.add(SavedProject(user_id=user.id, project_id=project_id))
            db.commit()
        except IntegrityError:
            # ذخیرهٔ هم‌زمان: کلید ترکیبی از ثبت تکراری جلوگیری کرده است
            db.rollback()

    return {"message": "پروژه ذخیره شد.", "is_saved": True}


@router.delete("/projects/{project_id}/save")
def unsave_project(
    project_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    db.query(SavedProject).filter(
        SavedProject.user_id == user.id, SavedProject.project_id == project_id
    ).delete(synchronize_session=False)
    db.commit()

    return {"message": "پروژه از ذخیره‌شده‌ها حذف شد.", "is_saved": False}
