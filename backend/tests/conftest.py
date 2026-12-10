"""تنظیمات تست‌ها: دیتابیس SQLite درون‌حافظه (بدون نیاز به SQL Server) و کاربران آزمایشی.

اجرا (داخل پوشهٔ backend):
    pip install -r requirements-dev.txt
    pytest -q
"""

import os
import sys
from pathlib import Path

# باید قبل از ایمپورت app تنظیم شود تا به‌جای SQL Server از SQLite درون‌حافظه استفاده شود
os.environ["DATABASE_URL"] = "sqlite://"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.schema import DefaultClause

from app import models  # noqa: F401  (ثبت همهٔ مدل‌ها روی Base)
from app.auth import forgot_password_limiter, login_limiter
from app.database import Base, SessionLocal, engine
from app.main import app as fastapi_app
from app.models import AdminAccount, User, UserRole
from app.security import hash_password, utcnow

PASSWORD = "Test1234"
_PASSWORD_HASH = hash_password(PASSWORD)  # یک بار محاسبه می‌شود (Argon2 عمداً کند است)

USERS = {
    "A": {"name": "کاربر الف", "email": "a@test.dev", "codemeli": "1111111111"},
    "B": {"name": "کاربر ب", "email": "b@test.dev", "codemeli": "2222222222"},
    "ADMIN": {"name": "مدیر", "email": "admin@test.dev", "codemeli": "3333333333"},
}

# شناسهٔ تب هر «صفحهٔ مستقل» (در مرورگر واقعی در sessionStorage همان تب نگهداری می‌شود)
TAB_A = "aaaaaaaaaaaaaaaaaaaa"
TAB_B = "bbbbbbbbbbbbbbbbbbbb"
TAB_C = "cccccccccccccccccccc"


def _sqlite_friendly_defaults() -> None:
    """مقدارهای پیش‌فرض مخصوص SQL Server (getutcdate/sysdatetime) را برای SQLite به زمان فعلی تبدیل می‌کند."""
    for table in Base.metadata.tables.values():
        for column in table.columns:
            default = column.server_default
            if default is not None and not isinstance(default.arg, str):
                column.server_default = DefaultClause(text("CURRENT_TIMESTAMP"))


_sqlite_friendly_defaults()


@pytest.fixture(autouse=True)
def database():
    """برای هر تست، دیتابیس تازه با سه کاربر (دو کاربر عادی و یک Admin)."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    login_limiter._hits.clear()
    forgot_password_limiter._hits.clear()

    ids = {}
    with SessionLocal() as db:
        for key, data in USERS.items():
            user = User(
                name=data["name"],
                phone=None,
                address="تهران",
                email=data["email"],
                codemeli=data["codemeli"],
                password_hash=_PASSWORD_HASH,
            )
            db.add(user)
            db.flush()
            ids[key] = user.id

            if key == "ADMIN":
                db.add(AdminAccount(user_id=user.id, granted_at=utcnow()))
            else:
                db.add(UserRole(user_id=user.id, role="Client"))
                db.add(UserRole(user_id=user.id, role="Freelancer"))
        db.commit()

    yield ids


@pytest.fixture
def ids(database):
    return database


@pytest.fixture
def new_client():
    """سازندهٔ کلاینت مستقل؛ هر کلاینت Cookie Jar جداگانه دارد (مثل یک مرورگر جدا)."""
    clients = []

    def factory() -> TestClient:
        client = TestClient(fastapi_app)
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.close()
