import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()


def _build_connection_string() -> str:
    # برای تست یا محیط‌های دیگر می‌شود مستقیم DATABASE_URL داد
    url = os.getenv("DATABASE_URL")
    if url:
        return url

    server = os.getenv("DB_SERVER")
    name = os.getenv("DB_NAME")
    driver = os.getenv("DB_DRIVER")

    if not (server and name and driver):
        raise RuntimeError(
            "تنظیمات دیتابیس ناقص است. DB_SERVER و DB_NAME و DB_DRIVER را در فایل backend/.env وارد کن."
        )

    return (
        f"mssql+pyodbc://@{server}/{name}"
        f"?driver={driver.replace(' ', '+')}"
        "&trusted_connection=yes"
    )


engine = create_engine(_build_connection_string(), pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
