"""Unit tests for marketplace role and account-status dependencies.

Run from the backend directory with:
    python -m unittest discover -s tests -v
"""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

# Avoid requiring a live SQL Server just to import dependency functions.
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from fastapi import HTTPException

from app.dependencies import (
    get_roles,
    inactive_message,
    require_admin,
    require_regular_user,
    require_role,
)
from app.models import AdminAccount, UserRole


class DependencyUnitTests(unittest.TestCase):
    def make_db(self, roles=(), admin=False):
        db = MagicMock()

        def query(model):
            query_mock = MagicMock()
            db.query.return_value = query_mock
            if model is UserRole:
                query_mock.filter.return_value.all.return_value = [
                    SimpleNamespace(role=role) for role in roles
                ]
            elif model is AdminAccount:
                query_mock.filter.return_value.first.return_value = (
                    SimpleNamespace(user_id=7) if admin else None
                )
            return query_mock

        db.query.side_effect = query
        return db
#تشخیص مدیر سیستم
    def test_get_roles_returns_assigned_roles(self):
        db = self.make_db(roles=("Client", "Freelancer"))
        self.assertEqual(get_roles(db, 7), ["Client", "Freelancer"])
#اجازه دسترسی به کاربر مجاز
    def test_get_roles_adds_admin_role_for_admin_account(self):
        db = self.make_db(roles=("Client",), admin=True)
        self.assertEqual(get_roles(db, 7), ["Client", "Admin"])
#اجازه دسترسی به کاربر مجاز
    def test_require_role_allows_user_with_requested_role(self):
        user = SimpleNamespace(id=7)
        db = self.make_db(roles=("Client", "Freelancer"))
        checker = require_role("Client")
        self.assertIs(checker(user=user, db=db), user)
#جلوگیری از دسترسی کاربر غیرمجاز
    def test_require_role_rejects_user_without_requested_role(self):
        user = SimpleNamespace(id=7)
        db = self.make_db(roles=("Freelancer",))
        checker = require_role("Client")
        with self.assertRaises(HTTPException) as raised:
            checker(user=user, db=db)
        self.assertEqual(raised.exception.status_code, 403)

    def test_require_role_rejects_admin_even_if_role_is_assigned(self):
        user = SimpleNamespace(id=7)
        db = self.make_db(roles=("Client", "Freelancer"), admin=True)
        checker = require_role("Client")
        with self.assertRaises(HTTPException) as raised:
            checker(user=user, db=db)
        self.assertEqual(raised.exception.status_code, 403)

    def test_require_regular_user_rejects_admin(self):
        user = SimpleNamespace(id=7)
        db = self.make_db(admin=True)
        with self.assertRaises(HTTPException) as raised:
            require_regular_user(user=user, db=db)
        self.assertEqual(raised.exception.status_code, 403)
#جلوگیری از دسترسی کاربر عادی به پنل مدیریت
    def test_require_admin_rejects_regular_user(self):
        user = SimpleNamespace(id=7)
        db = self.make_db(admin=False)
        with self.assertRaises(HTTPException) as raised:
            require_admin(user=user, db=db)
        self.assertEqual(raised.exception.status_code, 403)
#بررسی وضعیت حساب کاربری
    def test_inactive_message_distinguishes_blocked_account(self):
        blocked = SimpleNamespace(account_status="Blocked")
        pending = SimpleNamespace(account_status="Pending")
        self.assertIn("مسدود", inactive_message(blocked))
        self.assertIn("فعال نیست", inactive_message(pending))


if __name__ == "__main__":
    unittest.main()
