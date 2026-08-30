"""Resilient OpenWeather adapter with a transparent offline demo fallback."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from typing import Any

import requests
from flask import current_app


OPENWEATHER_CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
CACHE_TTL_SECONDS = 600
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_cache_lock = Lock()


def _demo_weather(reason: str = "Live weather is unavailable.") -> dict[str, Any]:
    fetched_at = datetime.now(timezone.utc)
    return {
        "mode": "demo",
        "is_demo": True,
        "source_label": "Demo weather data",
        "temperature": 94,
        "temperature_f": 94,
        "temperature_unit": "°F",
        "temperature_display": "94°F",
        "precipitation_mm": 0.0,
        "rainfall": "Very Low",
        "rainfall_label": "Very Low",
        "condition": "Hot and dry",
        "risk_level": "elevated",
        "risk_label": "Elevated",
        "risk_title": "Potential Drought Conditions",
        "headline": "Potential Drought Conditions",
        "message": "Hot, dry conditions may increase strain on community water supplies.",
        "description": "Hot, dry conditions may increase strain on community water supplies.",
        "status_floor": "conservation",
        "notice": reason,
        "fetched_at": fetched_at,
        "updated_display": fetched_at.strftime("%I:%M %p UTC"),
    }


def _live_weather(payload: dict[str, Any], units: str) -> dict[str, Any]:
    main = payload.get("main") or {}
    weather_rows = payload.get("weather") or []
    condition_row = weather_rows[0] if weather_rows else {}
    weather_id = int(condition_row.get("id") or 0)
    condition = str(condition_row.get("description") or "Current conditions").strip().title()
    temperature = float(main["temp"])
    wind_speed = float((payload.get("wind") or {}).get("speed") or 0)
    precipitation_mm = float(
        (payload.get("rain") or {}).get("1h")
        or (payload.get("rain") or {}).get("3h")
        or 0
    )

    normalized_units = (units or "imperial").lower()
    if normalized_units == "metric":
        temperature_f = temperature * 9 / 5 + 32
        wind_mph = wind_speed * 2.23694
        temperature_unit = "°C"
    elif normalized_units == "standard":
        temperature_f = (temperature - 273.15) * 9 / 5 + 32
        wind_mph = wind_speed * 2.23694
        temperature_unit = "K"
    else:
        temperature_f = temperature
        wind_mph = wind_speed
        temperature_unit = "°F"

    if 200 <= weather_id < 300 or weather_id == 781 or wind_mph >= 45:
        risk_level = "severe"
        risk_title = "Severe Weather Risk"
        message = "Current conditions may disrupt water operations. Follow local emergency guidance."
        status_floor = "critical"
    elif temperature_f >= 90 and precipitation_mm <= 0.2:
        risk_level = "elevated"
        risk_title = "Potential Drought Conditions"
        message = "Hot, dry conditions may increase strain on community water supplies."
        status_floor = "conservation"
    elif precipitation_mm >= 7.5 or 500 <= weather_id < 600:
        risk_level = "watch"
        risk_title = "Heavy Rainfall Advisory"
        message = "Rainfall may support supply recovery, while runoff and water quality should be monitored."
        status_floor = "watch"
    else:
        risk_level = "low"
        risk_title = "No Elevated Weather Risk"
        message = "No elevated weather-related water risk is indicated by current conditions."
        status_floor = "normal"

    if precipitation_mm <= 0.2:
        rainfall_label = "Very Low"
    elif precipitation_mm < 2.5:
        rainfall_label = "Light"
    elif precipitation_mm < 7.5:
        rainfall_label = "Moderate"
    else:
        rainfall_label = "Heavy"

    fetched_at = datetime.now(timezone.utc)
    temperature_display = f"{temperature:.0f}{temperature_unit}"
    return {
        "mode": "live",
        "is_demo": False,
        "source_label": "OpenWeather live data",
        "temperature": round(temperature, 1),
        "temperature_f": round(temperature_f, 1),
        "temperature_unit": temperature_unit,
        "temperature_display": temperature_display,
        "precipitation_mm": round(precipitation_mm, 1),
        "rainfall": rainfall_label,
        "rainfall_label": rainfall_label,
        "condition": condition,
        "risk_level": risk_level,
        "risk_label": risk_level.title(),
        "risk_title": risk_title,
        "headline": risk_title,
        "message": message,
        "description": message,
        "status_floor": status_floor,
        "notice": "Risk indicators are decision support, not a scientific forecast.",
        "fetched_at": fetched_at,
        "updated_display": fetched_at.strftime("%I:%M %p UTC"),
    }


def _cache_get(key: str) -> dict[str, Any] | None:
    with _cache_lock:
        cached = _cache.get(key)
        if not cached:
            return None
        stored_at, value = cached
        if monotonic() - stored_at >= CACHE_TTL_SECONDS:
            _cache.pop(key, None)
            return None
        return deepcopy(value)


def _cache_set(key: str, value: dict[str, Any]) -> dict[str, Any]:
    with _cache_lock:
        _cache[key] = (monotonic(), deepcopy(value))
    return value


def clear_weather_cache() -> None:
    """Clear process-local state; primarily useful to isolate tests."""

    with _cache_lock:
        _cache.clear()


def get_weather(city: Any) -> dict[str, Any]:
    """Return live current conditions or a fully functional demo snapshot."""

    configured_city = str(current_app.config.get("OPENWEATHER_CITY") or "").strip()
    city_name = str(getattr(city, "name", "") or "").strip()
    region = str(getattr(city, "region", "") or "").strip()
    location = configured_city or ", ".join(part for part in (city_name, region) if part)
    latitude = getattr(city, "latitude", None)
    longitude = getattr(city, "longitude", None)
    has_coordinates = latitude is not None and longitude is not None
    cache_key = (
        f"{float(latitude):.6f},{float(longitude):.6f}"
        if has_coordinates
        else (location.lower() or "default")
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    api_key = str(current_app.config.get("OPENWEATHER_API_KEY") or "").strip()
    demo_mode = current_app.config.get("DEMO_MODE", False)
    if isinstance(demo_mode, str):
        demo_mode = demo_mode.lower() in {"1", "true", "yes", "on"}
    if demo_mode:
        return _cache_set(cache_key, _demo_weather("Demo mode is enabled."))
    if not api_key:
        return _cache_set(cache_key, _demo_weather("No OpenWeather API key is configured."))

    units = str(current_app.config.get("OPENWEATHER_UNITS") or "imperial")
    timeout = float(current_app.config.get("WEATHER_REQUEST_TIMEOUT") or 4)
    params: dict[str, Any] = {"appid": api_key, "units": units}
    if has_coordinates:
        params.update({"lat": float(latitude), "lon": float(longitude)})
    else:
        params["q"] = location
    try:
        response = requests.get(
            OPENWEATHER_CURRENT_URL,
            params=params,
            timeout=timeout,
        )
        response.raise_for_status()
        weather = _live_weather(response.json(), units)
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        current_app.logger.warning("OpenWeather unavailable; using demo data: %s", exc)
        weather = _demo_weather("OpenWeather could not be reached; simulated conditions are shown.")
    return _cache_set(cache_key, weather)


# Friendly alias for callers/tests that use service-oriented naming.
get_weather_snapshot = get_weather
