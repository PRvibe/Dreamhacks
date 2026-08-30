"""Create the deterministic Harbor Point dataset used in the live demo."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from app import create_app
from app.extensions import db
from app.models import (
    Alert,
    AlertSeverity,
    AlertType,
    City,
    ConservationStatus,
    FacilityType,
    RequestReason,
    RequestStatus,
    RequestUrgency,
    User,
    UserRole,
    WaterReading,
    WaterRequest,
    WaterSource,
    WaterSourceType,
    utc_now,
)
from app.services.priority_service import calculate_for_request
from app.services.water_service import build_city_snapshot


DEMO_PASSWORD = "demo123"


def _user(
    name: str,
    email: str,
    city: City,
    *,
    role: UserRole = UserRole.CITIZEN,
    facility_type: FacilityType | None = None,
) -> User:
    user = User(
        name=name,
        email=email.lower(),
        city=city,
        role=role,
        is_critical_facility=facility_type is not None,
        facility_type=facility_type,
    )
    user.set_password(DEMO_PASSWORD)
    return user


def _add_readings(source: WaterSource, levels: list[int]) -> None:
    """Add one reading per day, ending at the source's current level."""

    now = utc_now()
    for days_ago, level in reversed(list(enumerate(reversed(levels)))):
        source.readings.append(
            WaterReading(
                level=Decimal(level),
                recorded_at=now - timedelta(days=days_ago),
            )
        )


def seed_database(*, reset: bool = True) -> dict[str, int]:
    """Build a known, reusable demo state and return record counts.

    The CLI entry point resets the local demo database by design. Passing
    ``reset=False`` makes repeated programmatic calls a no-op once Harbor Point
    exists, which is convenient for development utilities.
    """

    if reset:
        db.drop_all()
    db.create_all()

    existing = db.session.scalar(db.select(City).where(City.name == "Harbor Point"))
    if existing is not None:
        return {
            "cities": db.session.scalar(db.select(db.func.count(City.id))) or 0,
            "users": db.session.scalar(db.select(db.func.count(User.id))) or 0,
            "sources": db.session.scalar(db.select(db.func.count(WaterSource.id))) or 0,
            "requests": db.session.scalar(db.select(db.func.count(WaterRequest.id))) or 0,
            "alerts": db.session.scalar(db.select(db.func.count(Alert.id))) or 0,
        }

    city = City(
        name="Harbor Point",
        region="North Atlantic Coast",
        population=12_450,
        daily_consumption=Decimal("132400"),
        conservation_status=ConservationStatus.CONSERVATION,
        latitude=Decimal("18.465500"),
        longitude=Decimal("-66.105700"),
    )
    db.session.add(city)

    official = _user(
        "Elena Cruz",
        "official@happywater.demo",
        city,
        role=UserRole.OFFICIAL,
    )
    citizens = [
        _user("Maya Torres", "citizen@happywater.demo", city),
        _user("Harbor Point Community Clinic", "clinic@happywater.demo", city, facility_type=FacilityType.HOSPITAL),
        _user("Safe Harbor Emergency Shelter", "shelter@happywater.demo", city, facility_type=FacilityType.EMERGENCY_SHELTER),
        _user("Harbor Point Fire & Rescue", "fire@happywater.demo", city, facility_type=FacilityType.FIRE_DEPARTMENT),
        _user("Noah Bennett", "noah@happywater.demo", city),
        _user("Amara Joseph", "amara@happywater.demo", city),
        _user("Luis Rivera", "luis@happywater.demo", city),
        _user("Talia Brooks", "talia@happywater.demo", city),
        _user("Harbor Fisher Cooperative", "fisher@happywater.demo", city),
        _user("Seabreeze Assisted Living", "seabreeze@happywater.demo", city, facility_type=FacilityType.ASSISTED_LIVING),
    ]
    db.session.add_all([official, *citizens])

    source_specs = [
        (
            "North Reservoir",
            WaterSourceType.RESERVOIR,
            2_000_000,
            740_000,
            [836_000, 822_000, 808_000, 795_000, 781_000, 768_000, 754_000, 740_000],
        ),
        (
            "Coastal Aquifer",
            WaterSourceType.GROUNDWATER,
            1_000_000,
            580_000,
            [612_000, 608_000, 604_000, 599_000, 594_000, 589_000, 584_000, 580_000],
        ),
        (
            "Rainwater Storage",
            WaterSourceType.RAINWATER_STORAGE,
            500_000,
            115_000,
            [151_000, 146_000, 141_000, 136_000, 131_000, 125_000, 120_000, 115_000],
        ),
        (
            "Emergency Storage",
            WaterSourceType.EMERGENCY_STORAGE,
            500_000,
            405_000,
            [411_000, 410_000, 409_000, 408_000, 407_000, 406_000, 405_500, 405_000],
        ),
    ]
    sources: list[WaterSource] = []
    for name, source_type, capacity, current, readings in source_specs:
        source = WaterSource(
            city=city,
            name=name,
            type=source_type,
            capacity=Decimal(capacity),
            current_level=Decimal(current),
        )
        _add_readings(source, readings)
        sources.append(source)
    db.session.add_all(sources)
    db.session.flush()

    demo_weather = {
        "risk_level": "elevated",
        "status_floor": "conservation",
    }
    water_snapshot = build_city_snapshot(city, demo_weather)
    now = utc_now()

    request_specs = [
        # user, amount, reason category, details, urgency, age, status,
        # approved amount, official response
        (
            citizens[1],
            2_800,
            RequestReason.MEDICAL_NEED,
            "Sterilization and patient-care reserve for the community clinic.",
            RequestUrgency.CRITICAL,
            2,
            RequestStatus.PENDING,
            None,
            None,
        ),
        (
            citizens[2],
            1_600,
            RequestReason.EMERGENCY,
            "Emergency shelter intake has increased during the heat advisory.",
            RequestUrgency.HIGH,
            5,
            RequestStatus.PENDING,
            None,
            None,
        ),
        (
            citizens[8],
            6_500,
            RequestReason.BUSINESS_OPERATION,
            "Water for ice production and sanitary handling at the fishermen's cooperative.",
            RequestUrgency.MEDIUM,
            8,
            RequestStatus.PENDING,
            None,
            None,
        ),
        (
            citizens[4],
            350,
            RequestReason.HOUSEHOLD_SHORTAGE,
            "Household cistern is nearly empty; five residents are sharing the supply.",
            RequestUrgency.HIGH,
            10,
            RequestStatus.PENDING,
            None,
            None,
        ),
        (
            citizens[0],
            150,
            RequestReason.HOUSEHOLD_SHORTAGE,
            "Short-term household supply while a damaged cistern valve was repaired.",
            RequestUrgency.MEDIUM,
            13,
            RequestStatus.APPROVED,
            150,
            "Approved for the requested amount. Delivery window: 2–4 p.m.",
        ),
        (
            citizens[5],
            900,
            RequestReason.AGRICULTURE,
            "Keep a small community garden alive through the current dry spell.",
            RequestUrgency.LOW,
            19,
            RequestStatus.PARTIALLY_APPROVED,
            300,
            "Partially approved for essential crop beds only during conservation.",
        ),
        (
            citizens[6],
            4_000,
            RequestReason.OTHER,
            "Refill a private swimming pool before a family event.",
            RequestUrgency.LOW,
            22,
            RequestStatus.DENIED,
            0,
            "Denied while non-essential outdoor water use is restricted.",
        ),
        (
            citizens[9],
            2_200,
            RequestReason.MEDICAL_NEED,
            "Resident hydration, kitchen service, and sanitation reserve.",
            RequestUrgency.HIGH,
            1,
            RequestStatus.PENDING,
            None,
            None,
        ),
    ]

    requests: list[WaterRequest] = []
    for (
        requester,
        amount,
        category,
        reason,
        urgency,
        age_days,
        status,
        approved,
        response,
    ) in request_specs:
        recommendation = calculate_for_request(
            user=requester,
            amount_requested=amount,
            urgency=urgency,
            reason_category=category,
            water_snapshot=water_snapshot,
            weather_snapshot=demo_weather,
        )
        reviewed = status != RequestStatus.PENDING
        request = WaterRequest(
            user=requester,
            amount_requested=Decimal(amount),
            amount_approved=Decimal(approved) if approved is not None else None,
            reason_category=category,
            reason=reason,
            urgency=urgency,
            priority_score=recommendation["score"],
            priority_breakdown=recommendation["factors"],
            status=status,
            official_response=response,
            created_at=now - timedelta(days=age_days),
            reviewed_at=(now - timedelta(days=max(0, age_days - 1))) if reviewed else None,
            reviewed_by=official if reviewed else None,
        )
        requests.append(request)
    db.session.add_all(requests)

    alerts = [
        Alert(
            city=city,
            title="Drought Watch",
            message="Very low rainfall and high temperatures may increase pressure on Harbor Point's water supply.",
            severity=AlertSeverity.WARNING,
            alert_type=AlertType.DROUGHT,
            active=True,
            created_at=now - timedelta(hours=9),
        ),
        Alert(
            city=city,
            title="Conservation Level 2",
            message="Please reduce non-essential water use, delay vehicle washing, and report visible leaks.",
            severity=AlertSeverity.ADVISORY,
            alert_type=AlertType.CONSERVATION,
            active=True,
            created_at=now - timedelta(days=1),
        ),
        Alert(
            city=city,
            title="Protect Essential Services",
            message="Hospitals, shelters, fire services, and assisted-living facilities are receiving priority review.",
            severity=AlertSeverity.INFO,
            alert_type=AlertType.GENERAL,
            active=True,
            created_at=now - timedelta(days=2),
        ),
    ]
    db.session.add_all(alerts)
    db.session.commit()

    return {
        "cities": 1,
        "users": len(citizens) + 1,
        "sources": len(sources),
        "requests": len(requests),
        "alerts": len(alerts),
    }


def main() -> None:
    app = create_app()
    with app.app_context():
        counts = seed_database(reset=True)
        city = db.session.scalar(db.select(City).where(City.name == "Harbor Point"))
        snapshot = build_city_snapshot(city)
        print("HappyWater demo data is ready.")
        print(
            f"Harbor Point: {snapshot['percentage']:.0f}% available, "
            f"{snapshot['days_remaining']:.1f} estimated days remaining"
        )
        print(
            "Created "
            f"{counts['users']} users, {counts['sources']} sources, "
            f"{counts['requests']} requests, and {counts['alerts']} alerts."
        )
        print("Official: official@happywater.demo / demo123")
        print("Citizen: citizen@happywater.demo / demo123")


if __name__ == "__main__":
    main()
