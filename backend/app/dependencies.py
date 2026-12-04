from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, User, UserRole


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
    """کاربر واردشده را از نشست (Session) می‌خواند؛ در غیر این صورت 401."""
    user_id = request.session.get("user_id")

    if not user_id:
        raise HTTPException(status_code=401, detail="ابتدا وارد حساب کاربری خود شو.")

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        request.session.clear()
        raise HTTPException(status_code=401, detail="حساب کاربری پیدا نشد.")

    if user.account_status.lower() != "active":
        request.session.clear()
        raise HTTPException(status_code=403, detail=inactive_message(user))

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


def require_admin(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> User:
    """فقط حساب Admin."""
    if not is_admin(db, user.id):
        raise HTTPException(status_code=403, detail="این بخش فقط برای مدیر سیستم است.")
    return user
