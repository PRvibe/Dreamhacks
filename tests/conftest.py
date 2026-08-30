"""Shared isolated application, database, and browser-style test helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app import create_app
from app.extensions import db
from app.models import (
    City,
    ConservationStatus,
    RequestReason,
    RequestStatus,
    RequestUrgency,
    User,
    UserRole,
    WaterRequest,
    WaterSource,
    WaterSourceType,
)
from app.security import CSRF_SESSION_KEY


@pytest.fixture
def app(tmp_path: Path):
    database_path = (tmp_path / "happywater-test.db").as_posix()
    test_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "DEMO_MODE": True,
            "OPENWEATHER_API_KEY": "",
            "WATER_STATUS_THRESHOLDS": {
                "normal": 70.0,
                "watch": 50.0,
                "conservation": 30.0,
                "critical": 0.0,
            },
        }
    )

    with test_app.app_context():
        db.create_all()
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@dataclass
class BrowserActions:
    """Submit state-changing requests with the app's real CSRF contract."""

    client: Any

    def csrf_token(self) -> str:
        with self.client.session_transaction() as session:
            token = session.get(CSRF_SESSION_KEY)
            if token is None:
                token = "test-csrf-token"
                session[CSRF_SESSION_KEY] = token
            return str(token)

    def post(self, path: str, data: dict[str, Any] | None = None, **kwargs):
        payload = dict(data or {})
        payload.setdefault("csrf_token", self.csrf_token())
        return self.client.post(path, data=payload, **kwargs)

    def login(self, email: str, password: str = "demo123", **kwargs):
        return self.post(
            "/login", {"email": email, "password": password}, **kwargs
        )

    def login_as(self, user: User) -> None:
        with self.client.session_transaction() as session:
            session.clear()
            session["user_id"] = user.id
            session[CSRF_SESSION_KEY] = "test-csrf-token"

    def logout(self, **kwargs):
        return self.post("/logout", **kwargs)


@pytest.fixture
def browser(client) -> BrowserActions:
    return BrowserActions(client)


@pytest.fixture
def city(app) -> City:
    record = City(
        name="Harbor Point",
        region="Atlantic Coast",
        population=12_450,
        latitude=Decimal("25.761681"),
        longitude=Decimal("-80.191788"),
        daily_consumption=Decimal("132400"),
        conservation_status=ConservationStatus.CONSERVATION,
    )
    db.session.add(record)
    db.session.commit()
    return record


@pytest.fixture
def other_city(app) -> City:
    record = City(
        name="Pelican Bay",
        region="Gulf Coast",
        population=8_100,
        latitude=Decimal("26.570000"),
        longitude=Decimal("-81.790000"),
        daily_consumption=Decimal("84000"),
        conservation_status=ConservationStatus.WATCH,
    )
    db.session.add(record)
    db.session.commit()
    return record


def _make_user(
    *, name: str, email: str, role: UserRole, city: City, password: str = "demo123"
) -> User:
    user = User(name=name, email=email, role=role, city=city)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def citizen(app, city) -> User:
    return _make_user(
        name="Casey Rivera",
        email="citizen@happywater.demo",
        role=UserRole.CITIZEN,
        city=city,
    )


@pytest.fixture
def official(app, city) -> User:
    return _make_user(
        name="Jordan Lee",
        email="official@happywater.demo",
        role=UserRole.OFFICIAL,
        city=city,
    )


@pytest.fixture
def other_city_citizen(app, other_city) -> User:
    return _make_user(
        name="Morgan West",
        email="citizen@pelican.demo",
        role=UserRole.CITIZEN,
        city=other_city,
    )


@pytest.fixture
def other_city_official(app, other_city) -> User:
    return _make_user(
        name="Avery Chen",
        email="official@pelican.demo",
        role=UserRole.OFFICIAL,
        city=other_city,
    )


@pytest.fixture
def water_sources(app, city) -> list[WaterSource]:
    records = [
        WaterSource(
            city=city,
            name="North Reservoir",
            type=WaterSourceType.RESERVOIR,
            capacity=Decimal("2000000"),
            current_level=Decimal("740000"),
        ),
        WaterSource(
            city=city,
            name="Coastal Aquifer",
            type=WaterSourceType.GROUNDWATER,
            capacity=Decimal("1000000"),
            current_level=Decimal("580000"),
        ),
        WaterSource(
            city=city,
            name="Rainwater Storage",
            type=WaterSourceType.RAINWATER_STORAGE,
            capacity=Decimal("500000"),
            current_level=Decimal("115000"),
        ),
        WaterSource(
            city=city,
            name="Emergency Storage",
            type=WaterSourceType.EMERGENCY_STORAGE,
            capacity=Decimal("500000"),
            current_level=Decimal("405000"),
        ),
    ]
    db.session.add_all(records)
    db.session.commit()
    return records


@pytest.fixture
def pending_request(app, citizen) -> WaterRequest:
    record = WaterRequest(
        user=citizen,
        amount_requested=Decimal("250"),
        reason_category=RequestReason.HOUSEHOLD_SHORTAGE,
        reason="Our household cistern is nearly empty.",
        urgency=RequestUrgency.HIGH,
        priority_score=63,
        priority_breakdown=[
            {
                "label": "High urgency",
                "points": 40,
                "reason": "Urgent requests receive earlier review consideration.",
            }
        ],
        status=RequestStatus.PENDING,
    )
    db.session.add(record)
    db.session.commit()
    return record
