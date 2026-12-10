"""تست‌های ورود هم‌زمان چند کاربر با نشست‌های مستقل.

سناریوی اصلی: دو «تب» یک مرورگر (یک Cookie Jar مشترک) با دو حساب متفاوت.
هر تب با هدر X-Tab-Id شناخته می‌شود و کوکی اختصاصی خودش را دارد.
"""

import sys
from datetime import timedelta
from pathlib import Path

# با «python -m unittest discover -s tests» پوشهٔ backend در مسیر ایمپورت نیست؛ اضافه‌اش می‌کنیم
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import UserSession
from app.database import SessionLocal
from app.security import utcnow
from tests.conftest import PASSWORD, TAB_A, TAB_B, TAB_C, USERS

A, B, ADMIN = USERS["A"], USERS["B"], USERS["ADMIN"]


def tab(tab_id):
    return {"X-Tab-Id": tab_id} if tab_id else {}


def login(client, user, tab_id=None, password=PASSWORD):
    response = client.post(
        "/login", json={"email": user["email"], "password": password}, headers=tab(tab_id)
    )
    assert response.status_code == 200, response.text
    return response


def me(client, tab_id=None):
    return client.get("/me", headers=tab(tab_id))


def cookie_names(client):
    return {cookie.name for cookie in client.cookies.jar}


def test_login_returns_own_user_and_secure_cookie(new_client):
    """۱) ورود کاربر A و دریافت اطلاعات صحیح او از /me (کوکی HttpOnly و SameSite)."""
    client = new_client()
    response = login(client, A, TAB_A)

    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie
    assert f"freelancer_session_{TAB_A}".lower() in set_cookie

    data = me(client, TAB_A).json()
    assert data["email"] == A["email"] and data["is_admin"] is False
    assert sorted(data["roles"]) == ["Client", "Freelancer"]


def test_two_tabs_of_one_browser_stay_independent(new_client):
    """۲ تا ۴) ورود B در تب دوم، بدون تغییر نشست تب اول (Cookie Jar مشترک)."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)

    assert len(cookie_names(browser)) == 2  # دو کوکی با نام‌های متفاوت

    for _ in range(5):  # درخواست‌های متناوب: هیچ نشتی بین نشست‌ها نباید رخ دهد
        assert me(browser, TAB_A).json()["email"] == A["email"]
        assert me(browser, TAB_B).json()["email"] == B["email"]


def test_separate_browsers_are_independent(new_client):
    """دو کلاینت کاملاً مستقل (دو مرورگر) نیز نشست‌های مستقل دارند."""
    browser_a, browser_b = new_client(), new_client()
    login(browser_a, A)
    login(browser_b, B)

    assert me(browser_a).json()["email"] == A["email"]
    assert me(browser_b).json()["email"] == B["email"]


def test_logout_one_tab_keeps_the_other_signed_in(new_client):
    """۵) خروج A بدون خروج B؛ و توکن قدیمیِ A دیگر از سمت سرور معتبر نیست."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)
    old_token = browser.cookies.get(f"freelancer_session_{TAB_A}")

    assert browser.post("/logout", headers=tab(TAB_A)).status_code == 200

    assert me(browser, TAB_A).status_code == 401
    assert me(browser, TAB_B).json()["email"] == B["email"]

    # بازپخش (Replay) توکن قبلی با یک کلاینت تازه → باطل‌شده
    replay = new_client()
    replay.cookies.set(f"freelancer_session_{TAB_A}", old_token)
    assert me(replay, TAB_A).status_code == 401


def test_logout_without_session_is_harmless(new_client):
    assert new_client().post("/logout").status_code == 200


def test_user_cannot_touch_other_users_private_data(new_client):
    """۶) جلوگیری از دسترسی کاربر A به اطلاعات اختصاصی کاربر B."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)

    created = browser.post(
        "/projects",
        json={
            "title": "پروژهٔ خصوصی B", "description": "توضیحات", "pricing_type": "Fixed Price",
            "budget": 1000, "status": "Draft", "category_ids": [], "skill_ids": [],
        },
        headers=tab(TAB_B),
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["project"]["id"]

    body = {
        "title": "هک", "description": "x", "pricing_type": "Fixed Price", "budget": 5,
        "status": "Draft", "category_ids": [], "skill_ids": [],
    }
    assert browser.get(f"/projects/{project_id}", headers=tab(TAB_A)).status_code == 404  # پیش‌نویس نامرئی
    assert browser.put(f"/projects/{project_id}", json=body, headers=tab(TAB_A)).status_code == 403
    assert browser.delete(f"/projects/{project_id}", headers=tab(TAB_A)).status_code == 403
    assert browser.get(f"/projects/{project_id}/proposals", headers=tab(TAB_A)).status_code == 403
    assert browser.get(f"/projects/{project_id}/workspace", headers=tab(TAB_A)).status_code == 403
    assert browser.get(f"/projects/{project_id}/messages", headers=tab(TAB_A)).status_code == 403

    assert browser.get(f"/projects/{project_id}", headers=tab(TAB_B)).status_code == 200
    assert browser.get("/my-projects", headers=tab(TAB_A)).json()["items"] == []
    assert [p["id"] for p in browser.get("/my-projects", headers=tab(TAB_B)).json()["items"]] == [project_id]

    # پروفایل هر نشست مال همان کاربر است
    assert browser.get("/profile", headers=tab(TAB_A)).json()["email"] == A["email"]
    assert browser.get("/profile", headers=tab(TAB_B)).json()["email"] == B["email"]

    # پنل مدیریت فقط برای Admin
    assert browser.get("/admin/users", headers=tab(TAB_A)).status_code == 403


def test_no_session_leaks_to_requests_without_matching_tab(new_client):
    """۷) درخواست بدون تب یا با تب ناشناخته نباید از نشست تب‌های دیگر استفاده کند."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)

    assert me(browser).status_code == 401           # بدون شناسهٔ تب: کوکی پیش‌فرض وجود ندارد
    assert me(browser, TAB_C).status_code == 401    # تب ناشناخته
    browser.cookies.set(f"freelancer_session_{TAB_C}", "x" * 43)
    assert me(browser, TAB_C).status_code == 401    # توکن جعلی


def test_default_cookie_is_independent_from_tab_sessions(new_client):
    """کلاینت‌های API (بدون X-Tab-Id) با کوکی پیش‌فرض کار می‌کنند و با نشست تب‌ها قاطی نمی‌شوند."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B)  # بدون شناسهٔ تب

    assert me(browser).json()["email"] == B["email"]
    assert me(browser, TAB_A).json()["email"] == A["email"]


def test_invalid_tab_id_is_ignored(new_client):
    client = new_client()
    login(client, A, "bad id!")
    assert cookie_names(client) == {"freelancer_session"}
    assert me(client, "bad id!").json()["email"] == A["email"]


def test_session_expiry(new_client):
    """۸) رفتار نشست بعد از انقضا (و بعد از ابطال)."""
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)
    assert me(browser, TAB_A).status_code == 200

    with SessionLocal() as db:
        session = db.query(UserSession).order_by(UserSession.id).first()  # نشست A
        session.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    assert me(browser, TAB_A).status_code == 401              # منقضی‌شده
    assert me(browser, TAB_A).status_code == 401              # دوباره زنده نمی‌شود
    assert me(browser, TAB_B).json()["email"] == B["email"]   # نشست دیگر سالم است


def test_relogin_in_same_tab_revokes_previous_session(new_client):
    """ورود دوباره در همان تب، نشست قبلی را باطل می‌کند (جلوگیری از Session Fixation)."""
    browser = new_client()
    login(browser, A, TAB_A)
    first_token = browser.cookies.get(f"freelancer_session_{TAB_A}")

    login(browser, B, TAB_A)
    assert me(browser, TAB_A).json()["email"] == B["email"]

    replay = new_client()
    replay.cookies.set(f"freelancer_session_{TAB_A}", first_token)
    assert me(replay, TAB_A).status_code == 401


def test_sessions_are_separate_rows_and_tokens_are_hashed(new_client):
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, A, TAB_B)  # یک کاربر در دو تب → دو نشست مستقل
    token = browser.cookies.get(f"freelancer_session_{TAB_A}")

    with SessionLocal() as db:
        rows = db.query(UserSession).all()
        assert len(rows) == 2 and rows[0].token_hash != rows[1].token_hash
        assert all(row.token_hash != token and len(row.token_hash) == 64 for row in rows)

    browser.post("/logout", headers=tab(TAB_A))
    with SessionLocal() as db:
        revoked = db.query(UserSession).filter(UserSession.revoked_at.is_not(None)).count()
        assert revoked == 1  # فقط نشست همان تب باطل شده است
    assert me(browser, TAB_B).status_code == 200


def test_change_password_revokes_other_sessions_only(new_client):
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, A, TAB_B)

    response = browser.post(
        "/change-password",
        json={"current_password": PASSWORD, "new_password": "NewPass9999", "confirm_password": "NewPass9999"},
        headers=tab(TAB_A),
    )
    assert response.status_code == 200, response.text

    assert me(browser, TAB_A).status_code == 200  # نشست فعلی می‌ماند
    assert me(browser, TAB_B).status_code == 401  # نشست دیگر باطل شد
    login(new_client(), A, None, password="NewPass9999")


def test_blocking_a_user_revokes_only_that_users_sessions(new_client, ids):
    browser = new_client()
    login(browser, A, TAB_A)
    login(browser, B, TAB_B)
    login(browser, ADMIN, TAB_C)

    assert me(browser, TAB_C).json()["is_admin"] is True
    blocked = browser.patch(f"/admin/users/{ids['B']}/block", headers=tab(TAB_C))
    assert blocked.status_code == 200, blocked.text

    assert me(browser, TAB_B).status_code == 401
    assert me(browser, TAB_A).json()["email"] == A["email"]
    assert new_client().post("/login", json={"email": B["email"], "password": PASSWORD}).status_code == 403


def test_wrong_password_does_not_create_a_session(new_client):
    client = new_client()
    response = client.post("/login", json={"email": A["email"], "password": "Wrong1234"}, headers=tab(TAB_A))
    assert response.status_code == 401
    assert "set-cookie" not in response.headers and me(client, TAB_A).status_code == 401
