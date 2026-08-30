"""Authentication, password storage, session, and CSRF tests."""

from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import User, UserRole


def test_signup_creates_hashed_citizen_session(client, browser, city):
    response = browser.post(
        "/signup",
        {
            "name": "  Taylor   Morgan  ",
            "email": "Taylor@Example.com",
            "password": "safe-pass-123",
            "password_confirm": "safe-pass-123",
            "city_id": str(city.id),
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/citizen/dashboard")
    user = db.session.scalar(select(User).where(User.email == "taylor@example.com"))
    assert user is not None
    assert user.name == "Taylor Morgan"
    assert user.role is UserRole.CITIZEN
    assert user.city_id == city.id
    assert user.password_hash != "safe-pass-123"
    assert user.check_password("safe-pass-123")
    with client.session_transaction() as session:
        assert session["user_id"] == user.id


def test_signup_rejects_duplicate_email_and_short_password(
    client, browser, city, citizen
):
    response = browser.post(
        "/signup",
        {
            "name": "Duplicate User",
            "email": citizen.email.upper(),
            "password": "short",
            "password_confirm": "short",
            "city_id": str(city.id),
        },
    )

    assert response.status_code == 200
    assert b"at least 8 characters" in response.data
    assert b"already exists" in response.data
    assert db.session.scalar(select(db.func.count(User.id))) == 1


def test_login_redirects_each_role_to_its_dashboard(browser, citizen, official):
    citizen_response = browser.login(citizen.email)
    assert citizen_response.status_code == 302
    assert citizen_response.headers["Location"].endswith("/citizen/dashboard")

    browser.logout()
    official_response = browser.login(official.email)
    assert official_response.status_code == 302
    assert official_response.headers["Location"].endswith("/official/dashboard")


def test_login_rejects_invalid_credentials(browser, citizen):
    response = browser.login(citizen.email, "not-the-password")

    assert response.status_code == 200
    assert b"incorrect" in response.data.lower()


def test_logout_clears_authenticated_session(client, browser, citizen):
    browser.login(citizen.email)

    response = browser.logout()

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_state_changing_request_without_csrf_is_rejected(client, citizen):
    response = client.post(
        "/login", data={"email": citizen.email, "password": "demo123"}
    )

    assert response.status_code == 400
