"""Water availability, trend, and operational-status calculations."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterable

from flask import current_app, has_app_context


DEFAULT_THRESHOLDS = {
    "normal": 70.0,
    "watch": 50.0,
    "conservation": 30.0,
}
STATUS_ORDER = {"normal": 0, "watch": 1, "conservation": 2, "critical": 3}


def _number(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value or "")).strip().lower()


def _label(value: Any) -> str:
    enum_label = getattr(value, "label", None)
    if enum_label:
        return str(enum_label)
    return _enum_value(value).replace("_", " ").title()


def _display_gallons(value: Any) -> str:
    gallons = _number(value)
    absolute = abs(gallons)
    if absolute >= 1_000_000:
        text = f"{gallons / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    elif absolute >= 1_000:
        text = f"{gallons / 1_000:.1f}".rstrip("0").rstrip(".") + "k"
    else:
        text = f"{gallons:,.0f}"
    return f"{text} gal"


def _thresholds() -> dict[str, float]:
    """Normalize the configurable threshold mapping to numeric lower bounds."""

    configured = (
        current_app.config.get("WATER_STATUS_THRESHOLDS", {})
        if has_app_context()
        else {}
    )
    if not isinstance(configured, dict):
        return DEFAULT_THRESHOLDS.copy()

    result = DEFAULT_THRESHOLDS.copy()
    aliases = {
        "normal": ("normal", "NORMAL", "normal_min"),
        "watch": ("watch", "WATCH", "watch_min"),
        "conservation": ("conservation", "CONSERVATION", "conservation_min"),
    }
    for canonical, keys in aliases.items():
        for key in keys:
            if key in configured:
                try:
                    result[canonical] = float(configured[key])
                except (TypeError, ValueError):
                    pass
                break
    return result


def calculate_water_status(percentage: float) -> str:
    """Return a stable lowercase status for a supply percentage."""

    percentage = max(0.0, min(100.0, _number(percentage)))
    thresholds = _thresholds()
    if percentage >= thresholds["normal"]:
        return "normal"
    if percentage >= thresholds["watch"]:
        return "watch"
    if percentage >= thresholds["conservation"]:
        return "conservation"
    return "critical"


def combine_operational_status(water_status: Any, weather_status_floor: Any = "normal") -> str:
    """Use the more protective of supply status and weather risk status."""

    water_value = _enum_value(water_status) or "normal"
    weather_value = _enum_value(weather_status_floor) or "normal"
    if water_value not in STATUS_ORDER:
        water_value = "normal"
    if weather_value not in STATUS_ORDER:
        weather_value = "normal"
    return max((water_value, weather_value), key=STATUS_ORDER.get)


def _source_trend(source: Any, now: datetime) -> tuple[float, str]:
    readings: Iterable[Any] = getattr(source, "readings", ()) or ()
    week_ago = now - timedelta(days=7)
    recent = [
        reading
        for reading in readings
        if getattr(reading, "recorded_at", None)
        and _as_utc(getattr(reading, "recorded_at")) >= week_ago
    ]
    recent.sort(key=lambda reading: _as_utc(reading.recorded_at))
    capacity = _number(getattr(source, "capacity", 0))
    if len(recent) < 2 or capacity <= 0:
        return 0.0, "steady"

    first = _number(getattr(recent[0], "level", 0))
    last = _number(getattr(recent[-1], "level", 0))
    percentage_points = ((last - first) / capacity) * 100
    if percentage_points > 0.05:
        direction = "up"
    elif percentage_points < -0.05:
        direction = "down"
    else:
        direction = "steady"
    return round(percentage_points, 1), direction


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _build_history(sources: Iterable[Any]) -> list[dict[str, Any]]:
    """Aggregate source readings into a compact city-wide percentage series."""

    totals: dict[str, float] = defaultdict(float)
    capacities: dict[str, float] = defaultdict(float)
    for source in sources:
        capacity = _number(getattr(source, "capacity", 0))
        for reading in getattr(source, "readings", ()) or ():
            recorded_at = getattr(reading, "recorded_at", None)
            if not recorded_at:
                continue
            key = recorded_at.date().isoformat()
            totals[key] += _number(getattr(reading, "level", 0))
            capacities[key] += capacity

    history = []
    for date_key in sorted(totals)[-14:]:
        capacity = capacities[date_key]
        percentage = (totals[date_key] / capacity * 100) if capacity else 0
        history.append(
            {
                "date": date_key,
                "label": datetime.fromisoformat(date_key).strftime("%b %d"),
                "available": round(totals[date_key], 2),
                "percentage": round(percentage, 1),
                "value": round(percentage, 1),
                "level": round(percentage, 1),
            }
        )
    return history


def build_city_snapshot(city: Any, weather: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the single view model used by both dashboards and scoring."""

    sources = sorted(
        list(getattr(city, "water_sources", ()) or ()),
        key=lambda source: (
            getattr(source, "id", None) is None,
            getattr(source, "id", 0) or 0,
            str(getattr(source, "name", "")),
        ),
    )
    total_capacity = sum(_number(getattr(source, "capacity", 0)) for source in sources)
    total_available = sum(_number(getattr(source, "current_level", 0)) for source in sources)
    percentage = (total_available / total_capacity * 100) if total_capacity > 0 else 0.0
    percentage = round(max(0.0, min(100.0, percentage)), 1)

    water_status = calculate_water_status(percentage)
    weather_floor = (weather or {}).get("status_floor", "normal")
    status = combine_operational_status(water_status, weather_floor)
    now = datetime.now(timezone.utc)

    source_rows = []
    for source in sources:
        capacity = _number(getattr(source, "capacity", 0))
        current = _number(getattr(source, "current_level", 0))
        source_percentage = (current / capacity * 100) if capacity else 0
        trend, trend_direction = _source_trend(source, now)
        source_type = getattr(source, "type", getattr(source, "source_type", ""))
        source_rows.append(
            {
                "id": getattr(source, "id", None),
                "name": getattr(source, "name", "Water source"),
                "type": _enum_value(source_type),
                "type_label": _label(source_type),
                "capacity": round(capacity, 2),
                "capacity_display": _display_gallons(capacity),
                "current_level": round(current, 2),
                "current_display": _display_gallons(current),
                "percentage": round(max(0.0, min(100.0, source_percentage)), 1),
                "percent": round(max(0.0, min(100.0, source_percentage)), 1),
                "share_percent": round(current / total_available * 100, 1)
                if total_available > 0
                else 0.0,
                "trend": trend,
                "trend_percent": trend,
                "trend_direction": trend_direction,
                "trend_display": (
                    "Steady"
                    if trend_direction == "steady"
                    else f"{'↑' if trend_direction == 'up' else '↓'} {abs(trend):.1f}% this week"
                ),
                "trend_text": (
                    "Steady"
                    if trend_direction == "steady"
                    else f"{'↑' if trend_direction == 'up' else '↓'} {abs(trend):.1f}% this week"
                ),
                "updated_at": getattr(source, "updated_at", None),
            }
        )

    daily_consumption = _number(getattr(city, "daily_consumption", 0))
    days_remaining = (total_available / daily_consumption) if daily_consumption > 0 else None

    public_messages = {
        "normal": "Community supply is stable. Please continue using water thoughtfully.",
        "watch": "Supply conditions are being monitored. Please limit avoidable water use.",
        "conservation": "Please reduce non-essential water use while the community remains under conservation measures.",
        "critical": "Use water only for essential needs and follow current emergency guidance.",
    }
    reasons = []
    if water_status == "critical":
        reasons.append("Community water supply is below 30%")
    elif water_status == "conservation":
        reasons.append("Community water supply is below 50%")
    elif water_status == "watch":
        reasons.append("Community water supply is below 70%")
    if weather and _enum_value(weather.get("status_floor")) in {"conservation", "critical"}:
        reasons.append(weather.get("risk_title") or "Elevated environmental risk")
    if not reasons:
        reasons.append("Current supply is within the normal operating range")

    history = _build_history(sources)
    if len(history) >= 2:
        overall_change = round(history[-1]["percentage"] - history[0]["percentage"], 1)
        change_display = (
            "Steady this week"
            if abs(overall_change) < 0.05
            else f"{'Up' if overall_change > 0 else 'Down'} {abs(overall_change):.1f}% this week"
        )
    else:
        overall_change = 0.0
        change_display = "Recently updated"
    updated_values = [
        getattr(source, "updated_at", None)
        for source in sources
        if getattr(source, "updated_at", None) is not None
    ]
    updated_at = max(updated_values) if updated_values else getattr(city, "updated_at", None)

    return {
        "available": round(total_available, 2),
        "total_available": round(total_available, 2),
        "current_display": _display_gallons(total_available),
        "capacity": round(total_capacity, 2),
        "total_capacity": round(total_capacity, 2),
        "capacity_display": _display_gallons(total_capacity),
        "percentage": percentage,
        "percent": percentage,
        "water_status": water_status,
        "water_status_label": water_status.title(),
        "status": status,
        "status_label": status.title(),
        "status_slug": status,
        "public_message": public_messages[status],
        "status_message": public_messages[status],
        "reasons": reasons,
        "daily_consumption": round(daily_consumption, 2),
        "daily_consumption_display": _display_gallons(daily_consumption) + "/day",
        "days_remaining": round(days_remaining, 1) if days_remaining is not None else None,
        "overall_change": overall_change,
        "change_display": change_display,
        "updated_at": updated_at,
        "updated_display": updated_at.strftime("%b %d · %I:%M %p") if updated_at else None,
        "sources": source_rows,
        "history": history,
    }


def build_reading_views(city: Any, limit: int = 12) -> list[dict[str, Any]]:
    """Return the latest reading per source with prior-value context."""

    rows: list[dict[str, Any]] = []
    for source in list(getattr(city, "water_sources", ()) or ()):
        capacity = _number(getattr(source, "capacity", 0))
        readings = list(getattr(source, "readings", ()) or ())
        readings.sort(key=lambda item: _as_utc(item.recorded_at))
        if not readings:
            continue
        reading = readings[-1]
        previous_reading = readings[-2] if len(readings) > 1 else None
        level_gallons = _number(getattr(reading, "level", 0))
        previous_gallons = (
            _number(getattr(previous_reading, "level", 0))
            if previous_reading is not None
            else None
        )
        percentage = (level_gallons / capacity * 100) if capacity > 0 else 0
        percentage = round(max(0.0, min(100.0, percentage)), 1)
        previous_percentage = (
            round(max(0.0, min(100.0, previous_gallons / capacity * 100)), 1)
            if previous_gallons is not None and capacity > 0
            else None
        )
        change = (
            round(percentage - previous_percentage, 1)
            if previous_percentage is not None
            else 0.0
        )
        recorded_at = getattr(reading, "recorded_at", None)
        rows.append(
            {
                "id": getattr(reading, "id", None),
                "water_source": source,
                "source_name": getattr(source, "name", "Water source"),
                "level": percentage,
                "level_gallons": round(level_gallons, 2),
                "level_display": _display_gallons(level_gallons),
                "previous_level": previous_percentage,
                "change": change,
                "recorded_at": recorded_at,
                "recorded_display": recorded_at.strftime("%b %d, %Y · %I:%M %p")
                if recorded_at
                else "—",
            }
        )
    rows.sort(
        key=lambda item: _as_utc(item["recorded_at"])
        if item["recorded_at"]
        else datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return rows[: max(0, limit)]
