"""Deterministic, explainable water-request priority recommendations."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.constants import PRIORITY_LABEL_THRESHOLDS


URGENCY_POINTS = {"low": 10, "medium": 25, "high": 40, "critical": 55}
REASON_POINTS = {
    "household_shortage": 5,
    "medical_need": 15,
    "agriculture": 0,
    "business_operation": 0,
    "emergency": 15,
    "other": 0,
}
STATUS_POINTS = {"normal": 0, "watch": 5, "conservation": 10, "critical": 15}
WEATHER_POINTS = {"low": 0, "normal": 0, "watch": 3, "elevated": 5, "severe": 10}


def _value(value: Any) -> str:
    return str(getattr(value, "value", value or "")).strip().lower()


def _number(value: Any) -> float:
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def get_priority_label(score: int | float) -> str:
    for minimum, label in PRIORITY_LABEL_THRESHOLDS:
        if score >= minimum:
            return label
    return "Low"


def _display_gallons(value: Any) -> str:
    amount = _number(value)
    if amount == int(amount):
        return f"{amount:,.0f} gal"
    return f"{amount:,.2f} gal"


def build_request_view(request_item: Any) -> dict[str, Any]:
    """Present a request consistently on citizen and official pages."""

    score = int(getattr(request_item, "priority_score", 0) or 0)
    urgency_value = _value(getattr(request_item, "urgency", "low"))
    status_value = _value(getattr(request_item, "status", "pending"))
    reason_value = _value(getattr(request_item, "reason_category", "other"))
    created_at = getattr(request_item, "created_at", None)
    reviewed_at = getattr(request_item, "reviewed_at", None)
    amount_requested = getattr(request_item, "amount_requested", 0)
    amount_approved = getattr(request_item, "amount_approved", None)
    user = getattr(request_item, "user", None)
    band = get_priority_label(score)
    created_for_age = created_at
    if created_for_age is not None and created_for_age.tzinfo is None:
        created_for_age = created_for_age.replace(tzinfo=timezone.utc)
    age_seconds = (
        (datetime.now(timezone.utc) - created_for_age).total_seconds()
        if created_for_age is not None
        else None
    )
    is_new = bool(
        status_value == "pending"
        and age_seconds is not None
        and 0 <= age_seconds <= 86_400
    )
    previous_request_count = max(
        0,
        len(getattr(user, "requests", ()) or ()) - 1,
    )
    return {
        "id": getattr(request_item, "id", None),
        "display_id": f"HW-{1000 + int(getattr(request_item, 'id', 0) or 0)}",
        "user": user,
        "resident_name": getattr(user, "name", "Resident"),
        "amount_requested": amount_requested,
        "amount_display": _display_gallons(amount_requested),
        "amount_approved": amount_approved,
        "amount_approved_display": (
            _display_gallons(amount_approved) if amount_approved is not None else None
        ),
        "reason": getattr(request_item, "reason", ""),
        "reason_category": reason_value,
        "reason_label": reason_value.replace("_", " ").title(),
        "urgency": urgency_value.replace("_", " ").title(),
        "urgency_slug": urgency_value,
        "priority_score": score,
        "priority_band": band.upper(),
        "priority_label": band,
        "priority_slug": band.lower(),
        "priority_factors": getattr(request_item, "priority_breakdown", None) or [],
        "status": status_value.replace("_", " ").title(),
        "status_slug": status_value,
        "official_response": getattr(request_item, "official_response", None),
        "created_at": created_at,
        "created_display": created_at.strftime("%b %d, %Y") if created_at else "—",
        "created_month": created_at.strftime("%b") if created_at else "—",
        "created_day": created_at.strftime("%d").lstrip("0") if created_at else "—",
        "is_new": is_new,
        "reviewed_at": reviewed_at,
        "reviewed_display": reviewed_at.strftime("%b %d, %Y") if reviewed_at else None,
        "reviewed_by": getattr(request_item, "reviewed_by", None),
        "is_essential": bool(getattr(user, "is_critical_facility", False)),
        "previous_request_count": previous_request_count or "No recent requests",
        "facility_type": _value(getattr(user, "facility_type", "")),
        "model": request_item,
    }


def _factor(label: str, points: int, reason: str) -> dict[str, Any]:
    return {"label": label, "points": points, "reason": reason, "detail": reason}


def calculate_priority(
    *,
    urgency: Any,
    reason_category: Any,
    amount_requested: Any,
    daily_consumption: Any,
    conservation_status: Any,
    weather_risk: Any,
    is_critical_facility: bool = False,
) -> dict[str, Any]:
    """Calculate a 0–100 recommendation and the complete signed rationale."""

    urgency_value = _value(urgency)
    reason_value = _value(reason_category)
    status_value = _value(conservation_status)
    risk_value = _value(weather_risk)
    amount = max(0.0, _number(amount_requested))
    daily = max(0.0, _number(daily_consumption))
    factors: list[dict[str, Any]] = []

    urgency_points = URGENCY_POINTS.get(urgency_value, 0)
    factors.append(
        _factor(
            f"{urgency_value.replace('_', ' ').title() or 'Unspecified'} urgency",
            urgency_points,
            "Urgent requests receive earlier review consideration.",
        )
    )

    reason_points = REASON_POINTS.get(reason_value, 0)
    reason_label = reason_value.replace("_", " ").title() or "Other need"
    factors.append(
        _factor(
            reason_label,
            reason_points,
            "Medical and emergency needs receive additional recommendation weight."
            if reason_points
            else "This need category does not add special priority weight.",
        )
    )

    if is_critical_facility:
        factors.append(
            _factor(
                "Essential facility",
                20,
                "Hospitals, shelters, fire services, and assisted-living facilities support community safety.",
            )
        )

    supply_points = STATUS_POINTS.get(status_value, 0)
    factors.append(
        _factor(
            f"{status_value.title() or 'Normal'} community status",
            supply_points,
            "Lower community supply increases the need for careful, timely review."
            if supply_points
            else "Current supply does not add shortage weight.",
        )
    )

    weather_points = WEATHER_POINTS.get(risk_value, 0)
    factors.append(
        _factor(
            f"{risk_value.title() or 'Low'} weather risk",
            weather_points,
            "Environmental conditions may increase pressure on available supply."
            if weather_points
            else "Current weather does not add risk weight.",
        )
    )

    if daily > 0:
        volume_ratio = amount / daily
        if volume_ratio <= 0.005:
            volume_points = 3
            volume_reason = "The request is no more than 0.5% of typical community daily use."
        elif volume_ratio > 0.05:
            volume_points = -10
            volume_reason = "The request exceeds 5% of typical community daily use."
        elif volume_ratio > 0.02:
            volume_points = -5
            volume_reason = "The request exceeds 2% of typical community daily use."
        else:
            volume_points = 0
            volume_reason = "The requested volume is moderate relative to typical daily use."
    else:
        if amount <= 250:
            volume_points = 3
            volume_reason = "The requested volume is small."
        elif amount > 5_000:
            volume_points = -10
            volume_reason = "The requested volume is large and may require additional review."
        elif amount > 1_000:
            volume_points = -5
            volume_reason = "The requested volume is above the standard household range."
        else:
            volume_points = 0
            volume_reason = "The requested volume is within the standard review range."
    factors.append(_factor("Requested volume", volume_points, volume_reason))

    raw_score = sum(int(factor["points"]) for factor in factors)
    score = max(0, min(100, raw_score))
    label = get_priority_label(score)
    return {
        "score": score,
        "label": label,
        "label_slug": label.lower(),
        "factors": factors,
        "is_recommendation": True,
        "disclaimer": "This score recommends review order; local officials make the final decision.",
    }


def calculate_for_request(
    *,
    user: Any,
    amount_requested: Any,
    urgency: Any,
    reason_category: Any,
    water_snapshot: dict[str, Any],
    weather_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """Convenience adapter for route/model objects."""

    return calculate_priority(
        urgency=urgency,
        reason_category=reason_category,
        amount_requested=amount_requested,
        daily_consumption=water_snapshot.get("daily_consumption", 0),
        conservation_status=water_snapshot.get("status", "normal"),
        weather_risk=weather_snapshot.get("risk_level", "low"),
        is_critical_facility=bool(getattr(user, "is_critical_facility", False)),
    )


# Compatibility-friendly name for direct service imports.
calculate_priority_score = calculate_priority
