"""عکس پروفایل: آپلود (JPG/PNG)، حذف و نمایش."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.file_types import IMAGE_EXTENSIONS
from app.models import User, UserProfile
from app.uploads import delete_file, file_response, read_upload_body, save_file, validate_upload

router = APIRouter(tags=["Avatars"])

SUBDIR = "avatars"


def avatar_url(user_id: int, profile: UserProfile | None) -> str | None:
    """آدرس عکس پروفایل؛ بخش v (از نام تصادفی فایل) با هر تغییر عکس، کش مرورگر را تازه می‌کند."""
    if profile is None or not profile.avatar_file:
        return None
    return f"/avatars/{user_id}?v={profile.avatar_file[:8]}"


@router.post("/profile/avatar")
async def upload_avatar(
    request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """بدنهٔ درخواست خودِ عکس است (JPG یا PNG)؛ فقط عکس حساب خودِ کاربر تغییر می‌کند."""
    data = await read_upload_body(request, limit_bytes=int(settings.MAX_AVATAR_MB * 1024 * 1024))
    extension, mime = validate_upload(data, IMAGE_EXTENSIONS)  # نوع واقعی از محتوا

    stored_name = save_file(SUBDIR, data, extension)
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    old_name = None

    try:
        if profile is None:
            profile = UserProfile(user_id=user.id)
            db.add(profile)
        old_name = profile.avatar_file
        profile.avatar_file = stored_name
        profile.avatar_mime = mime
        db.commit()
    except Exception:
        db.rollback()
        delete_file(SUBDIR, stored_name)  # فایل بدون رکورد باقی نماند
        raise

    delete_file(SUBDIR, old_name)
    return {"message": "عکس پروفایل ذخیره شد.", "avatar_url": avatar_url(user.id, profile)}


@router.delete("/profile/avatar")
def delete_avatar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    old_name = profile.avatar_file if profile else None

    if profile is not None and old_name:
        profile.avatar_file = None
        profile.avatar_mime = None
        db.commit()
        delete_file(SUBDIR, old_name)

    return {"message": "عکس پروفایل حذف شد.", "avatar_url": None}


@router.get("/avatars/{user_id}")
def get_avatar(
    user_id: int, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """عکس پروفایل بخشی از پروفایل عمومی است و برای هر کاربر واردشده قابل مشاهده است."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None or not profile.avatar_file:
        raise HTTPException(status_code=404, detail="عکس پروفایل پیدا نشد.")

    extension = profile.avatar_file.rsplit(".", 1)[-1]
    return file_response(SUBDIR, profile.avatar_file, profile.avatar_mime, f"avatar.{extension}", False)
