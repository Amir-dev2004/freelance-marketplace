from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, User, UserRole
from app.sessions import current_session, revoke_session


def is_admin(db: Session, user_id: int) -> bool:
    return (
        db.query(AdminAccount).filter(AdminAccount.user_id == user_id).first()
        is not None
    )


def get_roles(db: Session, user_id: int) -> list[str]:
    roles = [
        row.role
        for row in db.query(UserRole).filter(UserRole.user_id == user_id).all()
    ]
    if is_admin(db, user_id):
        roles.append("Admin")
    return roles


def inactive_message(user: User) -> str:
    if user.account_status.lower() == "blocked":
        return "حساب کاربری شما توسط مدیر مسدود شده است."
    return "حساب کاربری شما فعال نیست."


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """کاربر واردشده را فقط از نشست معتبرِ همین درخواست (کوکی همین تب) تشخیص می‌دهد؛ در غیر این صورت 401."""
    session = current_session(db, request)

    if session is None:
        raise HTTPException(status_code=401, detail="ابتدا وارد حساب کاربری خود شو.")

    user = db.query(User).filter(User.id == session.user_id).first()

    if not user:
        revoke_session(db, session)
        raise HTTPException(status_code=401, detail="حساب کاربری پیدا نشد.")

    if user.account_status.lower() != "active":
        revoke_session(db, session)
        raise HTTPException(status_code=403, detail=inactive_message(user))

    request.state.session_id = session.id  # برای عملیاتی مثل «خروج بقیهٔ نشست‌ها»
    return user


def require_regular_user(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> User:
    """کاربر عادی (غیر Admin) که می‌تواند هم کارفرما باشد و هم فریلنسر."""
    if is_admin(db, user.id):
        raise HTTPException(
            status_code=403,
            detail="حساب مدیر مجاز به ثبت پروژه یا ارسال پیشنهاد نیست.",
        )
    return user


def require_role(role: str):
    """وابستگی کنترل نقش («Client» یا «Freelancer»)؛ حساب Admin هیچ‌وقت عبور نمی‌کند.

    مسیرهای برنامه از require_regular_user استفاده می‌کنند (هر کاربر عادی هم کارفرماست و هم فریلنسر)؛
    این تابع برای کنترل نقش مشخص و تست‌های واحد نگه داشته شده است.
    """

    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        roles = get_roles(db, user.id)
        if "Admin" in roles:
            raise HTTPException(
                status_code=403,
                detail="حساب مدیر مجاز به ثبت پروژه یا ارسال پیشنهاد نیست.",
            )
        if role not in roles:
            raise HTTPException(status_code=403, detail="برای این عملیات نقش لازم را نداری.")
        return user

    return checker


def require_admin(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> User:
    """فقط حساب Admin."""
    if not is_admin(db, user.id):
        raise HTTPException(status_code=403, detail="این بخش فقط برای مدیر سیستم است.")
    return user
