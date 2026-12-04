from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models import Project, Review, User


def rating_map(db: Session, user_ids: list[int]) -> dict[int, dict]:
    """میانگین و تعداد امتیازهای دریافتی چند کاربر را با یک کوئری برمی‌گرداند."""
    result = {user_id: {"average": None, "count": 0} for user_id in user_ids}
    if not user_ids:
        return result

    rows = (
        db.query(Review.reviewee_id, func.avg(Review.rating), func.count(Review.id))
        .filter(Review.reviewee_id.in_(user_ids))
        .group_by(Review.reviewee_id)
        .all()
    )
    for reviewee_id, average, count in rows:
        result[reviewee_id] = {"average": round(float(average), 1), "count": count}
    return result


def reviews_payload(db: Session, reviews: list[Review]) -> list[dict]:
    """نظرها را همراه با نام نظردهنده و عنوان پروژه (با دو کوئری) آماده می‌کند."""
    if not reviews:
        return []

    reviewers = {
        row.id: row.name
        for row in db.query(User.id, User.name).filter(User.id.in_({r.reviewer_id for r in reviews}))
    }
    projects = {
        row.id: row.title
        for row in db.query(Project.id, Project.title).filter(Project.id.in_({r.project_id for r in reviews}))
    }
    return [
        {
            "id": r.id,
            "rating": r.rating,
            "comment": r.comment,
            "created_at": r.created_at,
            "reviewer": {"id": r.reviewer_id, "name": reviewers.get(r.reviewer_id, "")},
            "project": {"id": r.project_id, "title": projects.get(r.project_id, "")},
        }
        for r in reviews
    ]


def reviews_for_user(db: Session, user_id: int, limit: int = 20, offset: int = 0) -> list[dict]:
    reviews = (
        db.query(Review)
        .filter(Review.reviewee_id == user_id)
        .order_by(desc(Review.created_at), desc(Review.id))
        .offset(offset)
        .limit(limit)
        .all()
    )
    return reviews_payload(db, reviews)
