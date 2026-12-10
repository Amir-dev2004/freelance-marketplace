import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _csv(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    # نشست‌ها سمت سرور (جدول UserSessions) نگهداری می‌شوند؛ کوکی فقط یک توکن تصادفی و مبهم دارد
    SESSION_COOKIE = "freelancer_session"
    SESSION_EXPIRE_HOURS = 12

    # امنیت کوکی: در محیط HTTPS حتماً COOKIE_SECURE=true بگذار.
    # اگر فرانت‌اند و API روی دو «سایت» متفاوت هستند: COOKIE_SAMESITE=none (همراه با COOKIE_SECURE=true)
    COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes")
    COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()

    # آدرس‌هایی که اجازه دارند از مرورگر به API درخواست بدهند (Live Server)
    FRONTEND_ORIGINS = _csv(
        "FRONTEND_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500"
    )
    # پایهٔ آدرس لینک بازیابی رمز عبور که در ترمینال چاپ می‌شود
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://127.0.0.1:5500/frontend")

    PASSWORD_RESET_MINUTES = 15

    # Rate Limiting: (حداکثر تعداد درخواست، بازهٔ زمانی بر حسب ثانیه) برای هر IP
    LOGIN_RATE_LIMIT = (5, 300)
    FORGOT_PASSWORD_RATE_LIMIT = (5, 900)
    CHANGE_PASSWORD_RATE_LIMIT = (5, 900)
    MESSAGE_RATE_LIMIT = (30, 60)  # حداکثر ۳۰ پیام در دقیقه برای هر کاربر

    # آپلود فایل (نمونه‌کار و گواهینامه)
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", BASE_DIR / "uploads")).resolve()
    MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "5"))          # عکس و PDF
    MAX_ARCHIVE_MB = float(os.getenv("MAX_ARCHIVE_MB", "20"))       # فایل ZIP
    MAX_AVATAR_MB = float(os.getenv("MAX_AVATAR_MB", "2"))          # عکس پروفایل
    MAX_PORTFOLIO_ITEMS = 30
    MAX_IMAGES_PER_PORTFOLIO_ITEM = 6
    MAX_CERTIFICATES = 20
    MAX_RESUMES = 10
    MAX_FILES_PER_DOCUMENT = 10


settings = Settings()

if settings.COOKIE_SAMESITE not in ("lax", "strict", "none"):
    raise RuntimeError("COOKIE_SAMESITE باید یکی از lax، strict یا none باشد.")
if settings.COOKIE_SAMESITE == "none" and not settings.COOKIE_SECURE:
    raise RuntimeError("COOKIE_SAMESITE=none فقط همراه با COOKIE_SECURE=true کار می‌کند.")
