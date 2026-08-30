"""Relational data model for HappyWater."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utc_now() -> datetime:
    """Return the current time as an aware UTC datetime."""

    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator[datetime]):
    """Persist UTC timestamps while returning aware datetimes on every backend."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, dialect: Any
    ) -> datetime | None:
        del dialect
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("UTCDateTime values must include timezone information")
        # SQLite does not retain offsets; storing normalized wall-clock UTC keeps
        # values portable across SQLite and production databases.
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(
        self, value: datetime | None, dialect: Any
    ) -> datetime | None:
        del dialect
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class DisplayEnum(str, Enum):
    """String enum with a presentation-friendly label."""

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()

    def __str__(self) -> str:
        return self.value


class UserRole(DisplayEnum):
    CITIZEN = "citizen"
    OFFICIAL = "official"


class ConservationStatus(DisplayEnum):
    NORMAL = "normal"
    WATCH = "watch"
    CONSERVATION = "conservation"
    CRITICAL = "critical"


class WaterSourceType(DisplayEnum):
    RESERVOIR = "reservoir"
    GROUNDWATER = "groundwater"
    RAINWATER_STORAGE = "rainwater_storage"
    DESALINATION = "desalination"
    EMERGENCY_STORAGE = "emergency_storage"


class RequestReason(DisplayEnum):
    HOUSEHOLD_SHORTAGE = "household_shortage"
    MEDICAL_NEED = "medical_need"
    AGRICULTURE = "agriculture"
    BUSINESS_OPERATION = "business_operation"
    EMERGENCY = "emergency"
    OTHER = "other"


class RequestUrgency(DisplayEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RequestStatus(DisplayEnum):
    PENDING = "pending"
    APPROVED = "approved"
    PARTIALLY_APPROVED = "partially_approved"
    DENIED = "denied"


class FacilityType(DisplayEnum):
    HOSPITAL = "hospital"
    EMERGENCY_SHELTER = "emergency_shelter"
    FIRE_DEPARTMENT = "fire_department"
    ASSISTED_LIVING = "assisted_living"
    OTHER_ESSENTIAL = "other_essential"


class AlertSeverity(DisplayEnum):
    INFO = "info"
    ADVISORY = "advisory"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertType(DisplayEnum):
    CONSERVATION = "conservation"
    DROUGHT = "drought"
    EMERGENCY = "emergency"
    WEATHER = "weather"
    GENERAL = "general"


def _enum_type(enum_class: type[DisplayEnum], name: str) -> SAEnum:
    """Store stable enum values instead of Python member names."""

    return SAEnum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda choices: [choice.value for choice in choices],
    )


class City(db.Model):
    __tablename__ = "cities"
    __table_args__ = (
        CheckConstraint("population >= 0", name="ck_city_population_nonnegative"),
        CheckConstraint(
            "daily_consumption >= 0", name="ck_city_daily_consumption_nonnegative"
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_city_latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_city_longitude_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    region: Mapped[str] = mapped_column(String(120), nullable=False)
    population: Mapped[int] = mapped_column(Integer, nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    daily_consumption: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    conservation_status: Mapped[ConservationStatus] = mapped_column(
        _enum_type(ConservationStatus, "conservation_status"),
        nullable=False,
        default=ConservationStatus.NORMAL,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    users: Mapped[list[User]] = relationship(
        back_populates="city", cascade="all, delete-orphan", passive_deletes=True
    )
    water_sources: Mapped[list[WaterSource]] = relationship(
        back_populates="city", cascade="all, delete-orphan", passive_deletes=True
    )
    alerts: Mapped[list[Alert]] = relationship(
        back_populates="city", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<City {self.name!r}>"


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_city_role", "city_id", "role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255, collation="NOCASE"), nullable=False, unique=True, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        _enum_type(UserRole, "user_role"),
        nullable=False,
        default=UserRole.CITIZEN,
    )
    city_id: Mapped[int] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False
    )
    is_critical_facility: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    facility_type: Mapped[FacilityType | None] = mapped_column(
        _enum_type(FacilityType, "facility_type"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )

    city: Mapped[City] = relationship(back_populates="users")
    requests: Mapped[list[WaterRequest]] = relationship(
        back_populates="user",
        foreign_keys="WaterRequest.user_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    reviewed_requests: Mapped[list[WaterRequest]] = relationship(
        back_populates="reviewed_by",
        foreign_keys="WaterRequest.reviewed_by_id",
    )

    def set_password(self, password: str) -> None:
        """Replace the stored hash for a non-empty plaintext password."""

        if not password:
            raise ValueError("Password cannot be empty")
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Return whether a plaintext password matches the stored hash."""

        return bool(password) and check_password_hash(self.password_hash, password)

    @property
    def is_official(self) -> bool:
        return self.role == UserRole.OFFICIAL

    def __repr__(self) -> str:
        return f"<User {self.email!r}>"


class WaterSource(db.Model):
    __tablename__ = "water_sources"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_water_source_capacity_positive"),
        CheckConstraint(
            "current_level >= 0", name="ck_water_source_level_nonnegative"
        ),
        CheckConstraint(
            "current_level <= capacity", name="ck_water_source_level_within_capacity"
        ),
        Index("ix_water_sources_city_type", "city_id", "type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    city_id: Mapped[int] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[WaterSourceType] = mapped_column(
        _enum_type(WaterSourceType, "water_source_type"), nullable=False
    )
    capacity: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    current_level: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    city: Mapped[City] = relationship(back_populates="water_sources")
    readings: Mapped[list[WaterReading]] = relationship(
        back_populates="water_source",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WaterReading.recorded_at",
    )

    @property
    def percentage_full(self) -> float:
        if not self.capacity:
            return 0.0
        return round(float(self.current_level / self.capacity * 100), 1)

    def __repr__(self) -> str:
        return f"<WaterSource {self.name!r}>"


class WaterReading(db.Model):
    __tablename__ = "water_readings"
    __table_args__ = (
        CheckConstraint("level >= 0", name="ck_water_reading_level_nonnegative"),
        Index(
            "ix_water_readings_source_recorded",
            "water_source_id",
            "recorded_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    water_source_id: Mapped[int] = mapped_column(
        ForeignKey("water_sources.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )

    water_source: Mapped[WaterSource] = relationship(back_populates="readings")

    def __repr__(self) -> str:
        return f"<WaterReading source={self.water_source_id} level={self.level}>"


class WaterRequest(db.Model):
    __tablename__ = "water_requests"
    __table_args__ = (
        CheckConstraint(
            "amount_requested > 0", name="ck_water_request_amount_positive"
        ),
        CheckConstraint(
            "amount_approved IS NULL OR amount_approved >= 0",
            name="ck_water_request_approved_nonnegative",
        ),
        CheckConstraint(
            "amount_approved IS NULL OR amount_approved <= amount_requested",
            name="ck_water_request_approved_within_requested",
        ),
        CheckConstraint(
            "priority_score IS NULL OR "
            "(priority_score >= 0 AND priority_score <= 100)",
            name="ck_water_request_priority_range",
        ),
        Index("ix_water_requests_user_created", "user_id", "created_at"),
        Index(
            "ix_water_requests_status_priority_created",
            "status",
            "priority_score",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    amount_requested: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_approved: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    reason_category: Mapped[RequestReason] = mapped_column(
        _enum_type(RequestReason, "request_reason"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    urgency: Mapped[RequestUrgency] = mapped_column(
        _enum_type(RequestUrgency, "request_urgency"), nullable=False
    )
    priority_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority_breakdown: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True
    )
    status: Mapped[RequestStatus] = mapped_column(
        _enum_type(RequestStatus, "request_status"),
        nullable=False,
        default=RequestStatus.PENDING,
    )
    official_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    user: Mapped[User] = relationship(
        back_populates="requests", foreign_keys=[user_id]
    )
    reviewed_by: Mapped[User | None] = relationship(
        back_populates="reviewed_requests", foreign_keys=[reviewed_by_id]
    )

    def __repr__(self) -> str:
        return f"<WaterRequest id={self.id} status={self.status.value!r}>"


class Alert(db.Model):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_city_active_created", "city_id", "active", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    city_id: Mapped[int] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        _enum_type(AlertSeverity, "alert_severity"), nullable=False
    )
    alert_type: Mapped[AlertType] = mapped_column(
        _enum_type(AlertType, "alert_type"), nullable=False
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )

    city: Mapped[City] = relationship(back_populates="alerts")

    def __repr__(self) -> str:
        return f"<Alert {self.title!r}>"
