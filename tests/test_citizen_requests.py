"""Citizen request validation, persistence, scoring, and ownership tests."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import RequestReason, RequestStatus, RequestUrgency, WaterRequest


def test_citizen_submits_persisted_scored_request(
    browser, citizen, water_sources
):
    browser.login_as(citizen)

    response = browser.post(
        "/citizen/request",
        {
            "amount_requested": "250.50",
            "reason_category": "household_shortage",
            "reason_details": "Our household cistern is nearly empty after a dry week.",
            "urgency": "high",
        },
    )

    assert response.status_code == 302
    saved = db.session.scalar(select(WaterRequest))
    assert saved is not None
    assert saved.user_id == citizen.id
    assert saved.amount_requested == Decimal("250.50")
    assert saved.reason_category is RequestReason.HOUSEHOLD_SHORTAGE
    assert saved.urgency is RequestUrgency.HIGH
    assert saved.status is RequestStatus.PENDING
    assert 0 <= saved.priority_score <= 100
    assert saved.priority_breakdown
    assert all(
        {"label", "points", "reason"} <= factor.keys()
        for factor in saved.priority_breakdown
    )
    assert response.headers["Location"].endswith(
        f"/citizen/request/{saved.id}?created=1"
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_requested": "0"},
        {"amount_requested": "10.999"},
        {"amount_requested": "1000001"},
        {"reason_category": "not-a-reason"},
        {"reason_details": "too short"},
        {"urgency": "immediate"},
    ],
)
def test_request_validation_does_not_persist_invalid_input(
    browser, citizen, overrides
):
    browser.login_as(citizen)
    payload = {
        "amount_requested": "250",
        "reason_category": "medical_need",
        "reason_details": "A sufficiently detailed explanation of the water need.",
        "urgency": "high",
    }
    payload.update(overrides)

    response = browser.post("/citizen/request", payload)

    assert response.status_code == 200
    assert db.session.scalar(select(db.func.count(WaterRequest.id))) == 0


def test_created_request_appears_in_citizens_history(
    client, browser, citizen, pending_request
):
    browser.login_as(citizen)

    response = client.get("/citizen/requests")

    assert response.status_code == 200
    assert b"250" in response.data
    assert b"Pending" in response.data


def test_citizen_can_open_own_request(client, browser, citizen, pending_request):
    browser.login_as(citizen)

    response = client.get(f"/citizen/request/{pending_request.id}")

    assert response.status_code == 200
    assert b"HW-1001" in response.data
