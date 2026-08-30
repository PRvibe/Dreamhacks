"""Water availability and configurable operational-status tests."""

from __future__ import annotations

import pytest

from app.services.water_service import build_city_snapshot, calculate_water_status


@pytest.mark.parametrize(
    ("percentage", "expected"),
    [
        (101, "normal"),
        (70, "normal"),
        (69.9, "watch"),
        (50, "watch"),
        (49.9, "conservation"),
        (30, "conservation"),
        (29.9, "critical"),
        (0, "critical"),
        (-5, "critical"),
    ],
)
def test_water_status_threshold_boundaries(app, percentage, expected):
    assert calculate_water_status(percentage) == expected


def test_city_snapshot_uses_weighted_gallon_totals(city, water_sources):
    snapshot = build_city_snapshot(city)

    assert snapshot["available"] == 1_840_000
    assert snapshot["capacity"] == 4_000_000
    assert snapshot["percentage"] == 46.0
    assert snapshot["status"] == "conservation"
    assert snapshot["days_remaining"] == 13.9
    assert len(snapshot["sources"]) == 4
    assert snapshot["sources"][0]["percentage"] == 37.0


def test_weather_can_raise_but_not_lower_operational_status(city, water_sources):
    severe = build_city_snapshot(city, {"status_floor": "critical"})
    favorable = build_city_snapshot(city, {"status_floor": "normal"})

    assert severe["water_status"] == "conservation"
    assert severe["status"] == "critical"
    assert favorable["status"] == "conservation"


def test_thresholds_come_from_application_config(app):
    app.config["WATER_STATUS_THRESHOLDS"] = {
        "normal": 80,
        "watch": 60,
        "conservation": 40,
        "critical": 0,
    }

    assert calculate_water_status(70) == "watch"
    assert calculate_water_status(39.9) == "critical"
