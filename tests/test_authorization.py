"""Role separation and community data-boundary tests."""

from __future__ import annotations

from decimal import Decimal

from app.extensions import db
from app.models import (
    Alert,
    AlertSeverity,
    AlertType,
    RequestReason,
    RequestStatus,
    RequestUrgency,
    WaterRequest,
)


def test_anonymous_user_is_redirected_to_login(client):
    response = client.get("/citizen/dashboard")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_citizen_cannot_open_official_dashboard(client, browser, citizen):
    browser.login_as(citizen)

    response = client.get("/official/dashboard")

    assert response.status_code == 403


def test_official_cannot_open_citizen_dashboard(client, browser, official):
    browser.login_as(official)

    response = client.get("/citizen/dashboard")

    assert response.status_code == 403


def test_citizen_cannot_read_another_citizens_request(
    client, browser, citizen, other_city_citizen
):
    other_request = WaterRequest(
        user=other_city_citizen,
        amount_requested=Decimal("100"),
        reason_category=RequestReason.OTHER,
        reason="A separate resident request for privacy testing.",
        urgency=RequestUrgency.LOW,
        status=RequestStatus.PENDING,
    )
    db.session.add(other_request)
    db.session.commit()
    browser.login_as(citizen)

    response = client.get(f"/citizen/request/{other_request.id}")

    assert response.status_code == 404


def test_official_cannot_read_request_from_another_city(
    client, browser, official, other_city_citizen
):
    other_request = WaterRequest(
        user=other_city_citizen,
        amount_requested=Decimal("100"),
        reason_category=RequestReason.OTHER,
        reason="A separate city request for authorization testing.",
        urgency=RequestUrgency.LOW,
        status=RequestStatus.PENDING,
    )
    db.session.add(other_request)
    db.session.commit()
    browser.login_as(official)

    response = client.get(f"/official/request/{other_request.id}")

    assert response.status_code == 404


def test_official_cannot_toggle_another_city_alert(
    browser, official, other_city
):
    alert = Alert(
        city=other_city,
        title="Pelican Bay Watch",
        message="This alert belongs to a different community.",
        severity=AlertSeverity.ADVISORY,
        alert_type=AlertType.WEATHER,
    )
    db.session.add(alert)
    db.session.commit()
    browser.login_as(official)

    response = browser.post(f"/official/alerts/{alert.id}/toggle")

    assert response.status_code == 404
    db.session.refresh(alert)
    assert alert.active is True
