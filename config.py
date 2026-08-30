"""Configuration for the HappyWater Flask application."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

# Local development values live in .env. Real environment variables still win.
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, *, default: bool = False) -> bool:
    """Parse a conventional environment-variable boolean."""

    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _sqlite_uri(path: Path) -> str:
    """Build a cross-platform absolute SQLite URI."""

    return f"sqlite:///{path.resolve().as_posix()}"


class Config:
    """Shared configuration with safe local-development defaults."""

    SECRET_KEY = os.getenv("SECRET_KEY") or "change-me-in-production"

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or _sqlite_uri(
        INSTANCE_DIR / "happywater.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY") or None
    OPENWEATHER_CITY = os.getenv("OPENWEATHER_CITY") or "Harbor Point"
    OPENWEATHER_UNITS = os.getenv("OPENWEATHER_UNITS") or "imperial"
    WEATHER_REQUEST_TIMEOUT = int(os.getenv("WEATHER_REQUEST_TIMEOUT", "5"))
    # Live weather is attempted when a key exists. Missing keys and provider
    # failures still fall back safely inside the weather service.
    DEMO_MODE = _as_bool(os.getenv("DEMO_MODE"), default=False)

    # Minimum overall availability percentage for each status. This is the
    # single source of truth consumed by the water-status service later.
    WATER_STATUS_THRESHOLDS = {
        "normal": 70.0,
        "watch": 50.0,
        "conservation": 30.0,
        "critical": 0.0,
    }


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_BY_NAME = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None) -> type[Config]:
    """Return the requested config class, defaulting to development."""

    config_name = (name or os.getenv("APP_ENV") or "development").strip().lower()
    return CONFIG_BY_NAME.get(config_name, DevelopmentConfig)
