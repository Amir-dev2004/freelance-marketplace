from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Category, Skill

router = APIRouter(tags=["Catalog"], dependencies=[Depends(get_current_user)])


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    categories = db.query(Category).order_by(Category.title).all()
    return [{"id": item.id, "title": item.title} for item in categories]


@router.get("/skills")
def list_skills(db: Session = Depends(get_db)):
    skills = db.query(Skill).order_by(Skill.name).all()
    return [{"id": item.id, "name": item.name} for item in skills]
