import hashlib
import secrets
from datetime import datetime, timezone

from pwdlib import PasswordHash

# Argon2 (الگوریتم اختصاصی Password Hashing)
password_hash = PasswordHash.recommended()

# برای یکسان‌سازی زمان پاسخ وقتی ایمیل وجود ندارد
_DUMMY_HASH = password_hash.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def verify_dummy_password(password: str) -> None:
    password_hash.verify(password, _DUMMY_HASH)


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def utcnow() -> datetime:
    """زمان فعلی UTC به‌صورت naive (مطابق ستون‌های datetime دیتابیس)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
