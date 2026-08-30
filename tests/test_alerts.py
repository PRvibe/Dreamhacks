"""Official conservation-alert creation, validation, and visibility tests."""

from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import Alert, AlertSeverity, AlertType


def test_official_creates_active_city_alert(browser, official):
    browser.login_as(official)

    response = browser.post(
        "/official/alerts",
        {
            "title": "Conservation Level 2",
            "message": "Please reduce non-essential water use until further notice.",
            "severity": "warning",
            "alert_type": "conservation",
        },
    )

    assert response.status_code == 302
    alert = db.session.scalar(select(Alert))
    assert alert is not None
    assert alert.city_id == official.city_id
    assert alert.severity is AlertSeverity.WARNING
    assert alert.alert_type is AlertType.CONSERVATION
    assert alert.active is True


def test_invalid_alert_is_not_persisted(browser, official):
    browser.login_as(official)

    response = browser.post(
        "/official/alerts",
        {
            "title": "No",
            "message": "short",
            "severity": "extreme",
            "alert_type": "prediction",
        },
    )

    assert response.status_code == 200
    assert db.session.scalar(select(db.func.count(Alert.id))) == 0


def test_citizen_cannot_create_alert(browser, citizen):
    browser.login_as(citizen)

    response = browser.post(
        "/official/alerts",
        {
            "title": "Unauthorized Alert",
            "message": "Citizens must not publish community-wide alerts.",
            "severity": "warning",
            "alert_type": "general",
        },
    )

    assert response.status_code == 403
    assert db.session.scalar(select(db.func.count(Alert.id))) == 0


def test_official_can_archive_own_city_alert(browser, official):
    alert = Alert(
        city=official.city,
        title="Drought Watch",
        message="Rainfall remains below the seasonal average.",
        severity=AlertSeverity.ADVISORY,
        alert_type=AlertType.DROUGHT,
    )
    db.session.add(alert)
    db.session.commit()
    browser.login_as(official)

    response = browser.post(f"/official/alerts/{alert.id}/toggle")

    assert response.status_code == 302
    db.session.refresh(alert)
    assert alert.active is False


def test_citizen_dashboard_only_shows_active_alerts_for_its_city(
    client, browser, citizen, other_city
):
    local = Alert(
        city=citizen.city,
        title="Harbor Point Conservation",
        message="Reduce non-essential water use in Harbor Point.",
        severity=AlertSeverity.WARNING,
        alert_type=AlertType.CONSERVATION,
    )
    inactive = Alert(
        city=citizen.city,
        title="Archived Local Alert",
        message="This alert has already been archived.",
        severity=AlertSeverity.INFO,
        alert_type=AlertType.GENERAL,
        active=False,
    )
    remote = Alert(
        city=other_city,
        title="Pelican Bay Emergency",
        message="This alert belongs to another community.",
        severity=AlertSeverity.CRITICAL,
        alert_type=AlertType.EMERGENCY,
    )
    db.session.add_all([local, inactive, remote])
    db.session.commit()
    browser.login_as(citizen)

    response = client.get("/citizen/dashboard")

    assert response.status_code == 200
    assert b"Harbor Point Conservation" in response.data
    assert b"Archived Local Alert" not in response.data
    assert b"Pelican Bay Emergency" not in response.data
