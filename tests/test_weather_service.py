"""OpenWeather mapping, caching boundary, and resilient fallback tests."""

from __future__ import annotations

import requests

from app.services import weather_service


class StubResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_demo_mode_returns_clearly_labeled_simulated_weather(app, city):
    weather_service.clear_weather_cache()
    app.config["DEMO_MODE"] = True

    result = weather_service.get_weather(city)

    assert result["is_demo"] is True
    assert result["mode"] == "demo"
    assert "demo" in result["source_label"].lower()
    assert result["status_floor"] == "conservation"


def test_missing_api_key_falls_back_without_network(app, city, monkeypatch):
    weather_service.clear_weather_cache()
    app.config.update(DEMO_MODE=False, OPENWEATHER_API_KEY="")

    def unexpected_request(*args, **kwargs):
        raise AssertionError("network should not be called without an API key")

    monkeypatch.setattr(weather_service.requests, "get", unexpected_request)
    result = weather_service.get_weather(city)

    assert result["is_demo"] is True
    assert "key" in result["notice"].lower()


def test_network_failure_uses_demo_fallback(app, city, monkeypatch):
    weather_service.clear_weather_cache()
    app.config.update(DEMO_MODE=False, OPENWEATHER_API_KEY="test-key")

    def fail_request(*args, **kwargs):
        raise requests.Timeout("offline")

    monkeypatch.setattr(weather_service.requests, "get", fail_request)
    result = weather_service.get_weather(city)

    assert result["is_demo"] is True
    assert "could not be reached" in result["notice"].lower()


def test_live_weather_uses_coordinates_and_maps_hot_dry_risk(
    app, city, monkeypatch
):
    weather_service.clear_weather_cache()
    app.config.update(
        DEMO_MODE=False,
        OPENWEATHER_API_KEY="test-key",
        OPENWEATHER_UNITS="imperial",
    )
    captured = {}

    def fake_get(url, *, params, timeout):
        captured.update(url=url, params=params, timeout=timeout)
        return StubResponse(
            {
                "main": {"temp": 96},
                "weather": [{"id": 800, "description": "clear sky"}],
                "wind": {"speed": 8},
            }
        )

    monkeypatch.setattr(weather_service.requests, "get", fake_get)
    result = weather_service.get_weather(city)

    assert captured["params"]["lat"] == float(city.latitude)
    assert captured["params"]["lon"] == float(city.longitude)
    assert captured["params"]["appid"] == "test-key"
    assert result["is_demo"] is False
    assert result["risk_level"] == "elevated"
    assert result["status_floor"] == "conservation"
    assert "drought" in result["risk_title"].lower()


def test_live_severe_condition_sets_critical_floor(app, city, monkeypatch):
    weather_service.clear_weather_cache()
    app.config.update(DEMO_MODE=False, OPENWEATHER_API_KEY="test-key")

    monkeypatch.setattr(
        weather_service.requests,
        "get",
        lambda *args, **kwargs: StubResponse(
            {
                "main": {"temp": 82},
                "weather": [{"id": 202, "description": "thunderstorm"}],
                "wind": {"speed": 20},
            }
        ),
    )

    result = weather_service.get_weather(city)

    assert result["risk_level"] == "severe"
    assert result["status_floor"] == "critical"
