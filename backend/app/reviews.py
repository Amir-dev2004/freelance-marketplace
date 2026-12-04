from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, is_admin, require_regular_user
from app.models import Review, User
from app.notifications import notify
from app.ratings import rating_map, reviews_for_user
from app.schemas import ReviewRequest
from app.workspace import get_participation

router = APIRouter(tags=["Reviews"])


@router.post("/projects/{project_id}/reviews", status_code=201)
def create_review(
    project_id: int,
    data: ReviewRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """ثبت نظر و امتیاز: فقط طرفین پروژهٔ تکمیل‌شده و حداکثر یک بار برای هر طرف."""
    part = get_participation(db, project_id, user)  # کاربر غیرمرتبط: ۴۰۳

    if part.project.project_status != "Completed":
        raise HTTPException(status_code=400, detail="فقط بعد از تکمیل پروژه می‌شود نظر و امتیاز ثبت کرد.")

    already = (
        db.query(Review.id)
        .filter(Review.project_id == project_id, Review.reviewer_id == user.id)
        .first()
    )
    if already:
        raise HTTPException(status_code=409, detail="قبلاً برای این پروژه نظر ثبت کرده‌ای.")

    reviewee = part.freelancer if part.role == "client" else part.client

    review = Review(
        project_id=project_id,
        reviewer_id=user.id,
        reviewee_id=reviewee.id,
        rating=data.rating,
        comment=data.comment,
    )
    try:
        db.add(review)
        notify(
            db, reviewee.id, "review",
            f"{user.name} برای پروژهٔ «{part.project.title}» به تو امتیاز {data.rating} از ۵ داد.",
            f"user-profile.html?id={reviewee.id}",
        )
        db.commit()
    except IntegrityError:
        # ثبت هم‌زمان: قید یکتای (پروژه، نظردهنده) از نظر تکراری جلوگیری می‌کند
        db.rollback()
        raise HTTPException(status_code=409, detail="قبلاً برای این پروژه نظر ثبت کرده‌ای.")

    return {"message": "نظر و امتیاز ثبت شد."}


@router.get("/users/{user_id}/reviews")
def list_user_reviews(
    user_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if target is None or is_admin(db, target.id):
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")

    total = db.query(func.count(Review.id)).filter(Review.reviewee_id == user_id).scalar()
    return {
        "rating": rating_map(db, [user_id])[user_id],
        "items": reviews_for_user(db, user_id, limit=page_size, offset=(page - 1) * page_size),
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }
