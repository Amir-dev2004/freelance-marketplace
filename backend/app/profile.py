from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func, true
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, is_admin
from app.avatars import avatar_url
from app.certificates import certificates_payload
from app.models import Certificate, PortfolioItem, Project, Proposal, Resume, Skill, User, UserProfile, UserSkill
from app.ratings import rating_map, reviews_for_user
from app.resumes import resumes_payload
from app.portfolio import images_by_item, portfolio_payload
from app.schemas import ProfileUpdateRequest

router = APIRouter(tags=["Profile"])


def _profile_payload(db: Session, user: User) -> dict:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    skills = (
        db.query(Skill)
        .join(UserSkill, UserSkill.skill_id == Skill.id)
        .filter(UserSkill.user_id == user.id)
        .order_by(Skill.name)
        .all()
    )

    return {
        "name": user.name,
        "email": user.email,
        "professional_title": profile.professional_title if profile else None,
        "bio": profile.bio if profile else None,
        "location": profile.location if profile else None,
        "avatar_url": avatar_url(user.id, profile),
        "skills": [{"id": skill.id, "name": skill.name} for skill in skills],
    }


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _profile_payload(db, user)


@router.put("/profile")
def update_profile(
    data: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.skill_ids and (
        db.query(Skill).filter(Skill.id.in_(data.skill_ids)).count() != len(data.skill_ids)
    ):
        raise HTTPException(status_code=400, detail="مهارت انتخاب‌شده معتبر نیست.")

    user.name = data.name

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)

    profile.professional_title = data.professional_title
    profile.bio = data.bio
    profile.location = data.location

    # جایگزینی مهارت‌های قبلی با مهارت‌های انتخاب‌شده
    db.query(UserSkill).filter(UserSkill.user_id == user.id).delete(
        synchronize_session=False
    )
    for skill_id in data.skill_ids:
        db.add(UserSkill(user_id=user.id, skill_id=skill_id))

    db.commit()

    return {"message": "پروفایل ذخیره شد.", "profile": _profile_payload(db, user)}


@router.get("/users/{user_id}/profile")
def get_public_profile(
    user_id: int, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """پروفایل عمومی یک کاربر: فقط نمونه‌کارها و مدارک عمومی (مالک همهٔ موارد خودش را می‌بیند)."""
    target = db.query(User).filter(User.id == user_id).first()

    # حساب مدیر پروفایل عمومی ندارد
    if target is None or is_admin(db, target.id):
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")

    is_self = target.id == viewer.id

    items_query = db.query(PortfolioItem).filter(PortfolioItem.user_id == target.id)
    certificates_query = db.query(Certificate).filter(Certificate.user_id == target.id)
    resumes_query = db.query(Resume).filter(Resume.user_id == target.id)
    if not is_self:
        items_query = items_query.filter(PortfolioItem.is_public == true())
        certificates_query = certificates_query.filter(Certificate.is_public == true())
        resumes_query = resumes_query.filter(Resume.is_public == true())

    items = items_query.order_by(desc(PortfolioItem.created_at), desc(PortfolioItem.id)).all()
    certificates = certificates_query.order_by(desc(Certificate.uploaded_at)).all()
    resumes = resumes_query.order_by(desc(Resume.created_at)).all()

    profile = _profile_payload(db, target)
    profile.pop("email")  # ایمیل عمومی نمایش داده نمی‌شود

    completed_as_freelancer = (
        db.query(func.count(Proposal.id))
        .join(Project, Project.id == Proposal.project_id)
        .filter(
            Proposal.freelancer_id == target.id,
            Proposal.status == "Accepted",
            Project.project_status == "Completed",
        )
        .scalar()
    )
    completed_as_client = (
        db.query(func.count(Project.id))
        .filter(Project.client_id == target.id, Project.project_status == "Completed")
        .scalar()
    )

    return {
        **profile,
        "id": target.id,
        "rating": rating_map(db, [target.id])[target.id],
        "reviews": reviews_for_user(db, target.id, limit=20),
        "completed_as_freelancer": completed_as_freelancer,
        "completed_as_client": completed_as_client,
        "is_self": is_self,
        "portfolio": portfolio_payload(items, images_by_item(db, [i.id for i in items])),
        "certificates": certificates_payload(db, certificates),
        "resumes": resumes_payload(db, resumes),
    }
