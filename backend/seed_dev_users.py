"""ساخت رمز عبور واقعی برای کاربران آزمایشی دیتابیس (فقط محیط توسعه).

داده‌های اولیهٔ freelancer_database.sql هش‌های نمایشی دارند و با آن‌ها نمی‌شود وارد شد.
این اسکریپت برای هر چهار کاربر آزمایشی رمز عبور مشخصی تعیین می‌کند.

اجرا (داخل پوشهٔ backend و با فعال بودن محیط مجازی):
    python seed_dev_users.py
"""

from app.database import SessionLocal
from app.models import AdminAccount, User, UserRole
from app.security import hash_password

DEV_PASSWORD = "Test1234"
DEV_EMAILS = [
    "ali@example.com",       # مدیر (Admin)
    "sara@example.com",
    "mohammad@example.com",
    "negar@example.com",
]


def main() -> None:
    db = SessionLocal()
    try:
        for email in DEV_EMAILS:
            user = db.query(User).filter(User.email == email).first()
            if user is None:
                print(f"پیدا نشد (دیتابیس را اجرا کردی؟): {email}")
                continue

            user.password_hash = hash_password(DEV_PASSWORD)

            is_admin = (
                db.query(AdminAccount).filter(AdminAccount.user_id == user.id).first()
            )
            if not is_admin:
                for role in ("Client", "Freelancer"):
                    exists = (
                        db.query(UserRole)
                        .filter(UserRole.user_id == user.id, UserRole.role == role)
                        .first()
                    )
                    if not exists:
                        db.add(UserRole(user_id=user.id, role=role))

            print(f"آماده شد: {email}")

        db.commit()
        print(f"\nرمز عبور همهٔ کاربران آزمایشی: {DEV_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
