"""Official approval, partial approval, denial, and audit-field tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.extensions import db
from app.models import RequestStatus


@pytest.mark.parametrize(
    ("decision", "amount", "expected_status", "expected_amount"),
    [
        ("approved", "", RequestStatus.APPROVED, Decimal("250.00")),
        (
            "partially_approved",
            "125.50",
            RequestStatus.PARTIALLY_APPROVED,
            Decimal("125.50"),
        ),
        ("denied", "", RequestStatus.DENIED, Decimal("0.00")),
    ],
)
def test_official_decision_persists_with_audit_fields(
    browser,
    official,
    pending_request,
    decision,
    amount,
    expected_status,
    expected_amount,
):
    browser.login_as(official)

    response = browser.post(
        f"/official/request/{pending_request.id}/decision",
        {
            "decision": decision,
            "amount_approved": amount,
            "official_response": "Reviewed against current community conditions.",
        },
    )

    assert response.status_code == 302
    db.session.refresh(pending_request)
    assert pending_request.status is expected_status
    assert pending_request.amount_approved == expected_amount
    assert pending_request.official_response.startswith("Reviewed")
    assert pending_request.reviewed_by_id == official.id
    assert pending_request.reviewed_at is not None
    assert pending_request.reviewed_at.utcoffset().total_seconds() == 0


@pytest.mark.parametrize("amount", ["0", "250", "251", "not-a-number", "12.345"])
def test_invalid_partial_approval_keeps_request_pending(
    browser, official, pending_request, amount
):
    browser.login_as(official)

    response = browser.post(
        f"/official/request/{pending_request.id}/decision",
        {
            "decision": "partially_approved",
            "amount_approved": amount,
            "official_response": "Testing validation.",
        },
    )

    assert response.status_code == 302
    db.session.refresh(pending_request)
    assert pending_request.status is RequestStatus.PENDING
    assert pending_request.amount_approved is None
    assert pending_request.reviewed_by_id is None


def test_citizen_cannot_make_an_official_decision(browser, citizen, pending_request):
    browser.login_as(citizen)

    response = browser.post(
        f"/official/request/{pending_request.id}/decision",
        {"decision": "approved", "official_response": "Not authorized."},
    )

    assert response.status_code == 403
    db.session.refresh(pending_request)
    assert pending_request.status is RequestStatus.PENDING


def test_official_cannot_decide_request_from_another_city(
    browser, other_city_official, pending_request
):
    browser.login_as(other_city_official)

    response = browser.post(
        f"/official/request/{pending_request.id}/decision",
        {"decision": "approved", "official_response": "Wrong city."},
    )

    assert response.status_code == 404
    db.session.refresh(pending_request)
    assert pending_request.status is RequestStatus.PENDING
