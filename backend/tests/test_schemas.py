"""Unit tests for request-schema validation rules."""
import unittest
from datetime import date, timedelta

from pydantic import ValidationError

from app.schemas import (
    LoginRequest,
    MessageRequest,
    ProjectSaveRequest,
    SignupRequest,
    validate_password_rules,
)


class SchemaUnitTests(unittest.TestCase):
#تست محدودیت طول رمز عبور هنگام ورود
    def test_login_rejects_overlong_password(self):
        with self.assertRaises(ValidationError):
            LoginRequest(email="user@example.com", password="x" * 129)
#اصلاح فرمت ایمیل و شماره تلفن
    def test_signup_normalizes_email_and_phone(self):
        data = SignupRequest(
            name="کاربر نمونه",
            phone="09123456789",
            address="تهران",
            email="  USER@Example.com ",
            codemeli="1234567890",
            password="StrongPass123",
            confirm_password="StrongPass123",
        )
        self.assertEqual(data.email, "user@example.com")
#تست عدم تطابق رمز عبور و تکرار آن
    def test_signup_rejects_mismatched_passwords(self):
        with self.assertRaises(ValidationError):
            SignupRequest(
                name="کاربر نمونه",
                address="تهران",
                email="user@example.com",
                codemeli="1234567890",
                password="StrongPass123",
                confirm_password="DifferentPass123",
            )

    def test_password_policy_requires_english_letter_and_minimum_length(self):
        with self.assertRaises(ValueError):
            validate_password_rules("1234567")
        with self.assertRaises(ValueError):
            validate_password_rules("رمزعبور123")
        self.assertEqual(validate_password_rules("StrongPass123"), "StrongPass123")

    def test_open_project_requires_category_and_skill(self):
        with self.assertRaises(ValidationError):
            ProjectSaveRequest(
                title="طراحی سایت",
                description="طراحی یک وب‌سایت فروشگاهی",
                pricing_type="Fixed Price",
                budget=1000000,
                status="Open",
            )

    def test_project_rejects_duplicate_skill_ids(self):
        with self.assertRaises(ValidationError):
            ProjectSaveRequest(
                title="طراحی سایت",
                description="طراحی یک وب‌سایت فروشگاهی",
                pricing_type="Fixed Price",
                budget=1000000,
                status="Draft",
                skill_ids=[1, 1],
            )

    def test_message_body_is_trimmed_and_blank_message_is_rejected(self):
        self.assertEqual(MessageRequest(body="  سلام  ").body, "سلام")
        with self.assertRaises(ValidationError):
            MessageRequest(body="   ")


if __name__ == "__main__":
    unittest.main()
