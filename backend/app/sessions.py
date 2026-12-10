"""مدیریت نشست‌های مستقل (Multi-Session).

هر «تب» مرورگر یک شناسهٔ تصادفی (X-Tab-Id) دارد و کوکی احراز هویتش نام اختصاصی دارد:
    freelancer_session_<tab-id>
پس ورود کاربر دوم در تب دوم، کوکی تب اول را عوض نمی‌کند (کوکی‌ها بین تب‌های یک مرورگر
مشترک‌اند، اما نامشان فرق دارد). شناسهٔ تب اعتبار نیست؛ اعتبار فقط توکنِ HttpOnly داخل کوکی
است که هش آن در جدول UserSessions نگهداری می‌شود.

درخواست‌هایی که نمی‌توانند هدر بفرستند (عکس و لینک فایل) شناسهٔ تب را در پارامتر ?tab= می‌آورند.
بدون شناسهٔ تب (مثلاً Swagger یا ابزارهای API) کوکی پیش‌فرض freelancer_session استفاده می‌شود.
"""

import hashlib
import re
import secrets
from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.models import UserSession
from app.security import utcnow

TAB_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{16,64}$")


def request_tab_id(request: Request) -> str | None:
    """شناسهٔ تب از هدر X-Tab-Id یا پارامتر tab؛ مقدار نامعتبر نادیده گرفته می‌شود."""
    candidate = request.headers.get("x-tab-id") or request.query_params.get("tab")
    if candidate and TAB_ID_PATTERN.fullmatch(candidate):
        return candidate
    return None


def cookie_name(tab_id: str | None) -> str:
    return f"{settings.SESSION_COOKIE}_{tab_id}" if tab_id else settings.SESSION_COOKIE


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, request: Request, response: Response, user_id: int) -> UserSession:
    """نشست تازه (با توکن تصادفی ۲۵۶ بیتی) می‌سازد و کوکی HttpOnly همین تب را تنظیم می‌کند."""
    token = secrets.token_urlsafe(32)
    now = utcnow()

    session = UserSession(
        user_id=user_id,
        token_hash=_hash(token),
        created_at=now,
        expires_at=now + timedelta(hours=settings.SESSION_EXPIRE_HOURS),
        user_agent=(request.headers.get("user-agent") or "")[:200] or None,
        ip_address=request.client.host if request.client else None,
    )
    db.add(session)

    # پاکسازی نشست‌های خیلی قدیمیِ منقضی‌شده
    db.query(UserSession).filter(UserSession.expires_at < now - timedelta(days=1)).delete(
        synchronize_session=False
    )
    db.commit()

    response.set_cookie(
        key=cookie_name(request_tab_id(request)),
        value=token,
        max_age=settings.SESSION_EXPIRE_HOURS * 3600,
        path="/",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )
    return session


def current_session(db: Session, request: Request) -> UserSession | None:
    """نشست معتبر (باطل‌نشده و منقضی‌نشده) همین درخواست؛ فقط از کوکی همین تب."""
    token = request.cookies.get(cookie_name(request_tab_id(request)))
    if not token:
        return None

    return (
        db.query(UserSession)
        .filter(
            UserSession.token_hash == _hash(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .first()
    )


def revoke_session(db: Session, session: UserSession) -> None:
    """فقط همین نشست باطل می‌شود؛ نشست‌های دیگر (حتی همان کاربر) دست‌نخورده می‌مانند."""
    session.revoked_at = utcnow()
    db.commit()


def revoke_user_sessions(db: Session, user_id: int, except_session_id: int | None = None) -> None:
    """همهٔ نشست‌های فعال یک کاربر را باطل می‌کند (commit را فراخواننده انجام می‌دهد)."""
    query = db.query(UserSession).filter(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if except_session_id is not None:
        query = query.filter(UserSession.id != except_session_id)
    query.update({UserSession.revoked_at: utcnow()}, synchronize_session=False)


def clear_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(
        key=cookie_name(request_tab_id(request)),
        path="/",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )
