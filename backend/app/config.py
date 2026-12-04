import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _csv(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key")
    SESSION_COOKIE = "freelancer_session"
    SESSION_EXPIRE_HOURS = 12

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
    MAX_PORTFOLIO_ITEMS = 30
    MAX_IMAGES_PER_PORTFOLIO_ITEM = 6
    MAX_CERTIFICATES = 20
    MAX_RESUMES = 10
    MAX_FILES_PER_DOCUMENT = 10


settings = Settings()
