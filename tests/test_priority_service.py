"""Deterministic and explainable priority recommendation tests."""

from __future__ import annotations

from app.services.priority_service import (
    calculate_for_request,
    calculate_priority,
    get_priority_label,
)


def test_priority_result_is_deterministic_and_explained():
    inputs = {
        "urgency": "high",
        "reason_category": "household_shortage",
        "amount_requested": 250,
        "daily_consumption": 132_400,
        "conservation_status": "conservation",
        "weather_risk": "elevated",
        "is_critical_facility": False,
    }

    first = calculate_priority(**inputs)
    second = calculate_priority(**inputs)

    assert first == second
    assert first["score"] == 63
    assert first["label"] == "Medium"
    assert first["is_recommendation"] is True
    assert "final decision" in first["disclaimer"].lower()
    assert all({"label", "points", "reason"} <= factor.keys() for factor in first["factors"])


def test_critical_facility_factor_is_visible_and_changes_score():
    base = {
        "urgency": "high",
        "reason_category": "medical_need",
        "amount_requested": 500,
        "daily_consumption": 132_400,
        "conservation_status": "conservation",
        "weather_risk": "elevated",
    }

    household = calculate_priority(**base, is_critical_facility=False)
    facility = calculate_priority(**base, is_critical_facility=True)

    assert facility["score"] == household["score"] + 20
    essential = next(
        factor for factor in facility["factors"] if factor["label"] == "Essential facility"
    )
    assert essential["points"] == 20


def test_score_clamps_to_100_and_large_volume_penalty_is_signed():
    result = calculate_priority(
        urgency="critical",
        reason_category="emergency",
        amount_requested=10_000,
        daily_consumption=100_000,
        conservation_status="critical",
        weather_risk="severe",
        is_critical_facility=True,
    )

    assert result["score"] == 100
    assert result["label"] == "Critical"
    volume = next(
        factor for factor in result["factors"] if factor["label"] == "Requested volume"
    )
    assert volume["points"] == -10


def test_request_adapter_reads_critical_facility_flag(citizen):
    citizen.is_critical_facility = True
    result = calculate_for_request(
        user=citizen,
        amount_requested=250,
        urgency="high",
        reason_category="medical_need",
        water_snapshot={"daily_consumption": 132_400, "status": "conservation"},
        weather_snapshot={"risk_level": "elevated"},
    )

    assert any(factor["label"] == "Essential facility" for factor in result["factors"])


def test_priority_labels_cover_all_bands():
    assert get_priority_label(100) == "Critical"
    assert get_priority_label(90) == "Critical"
    assert get_priority_label(89) == "High"
    assert get_priority_label(70) == "High"
    assert get_priority_label(69) == "Medium"
    assert get_priority_label(40) == "Medium"
    assert get_priority_label(39) == "Low"
