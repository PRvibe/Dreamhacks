"""Protected operations dashboard, review queue, alerts, and water views."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from flask import abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.constants import normalize_choice
from app.decorators import official_required
from app.extensions import db
from app.models import (
    Alert,
    AlertSeverity,
    AlertType,
    RequestStatus,
    RequestUrgency,
    User,
    WaterRequest,
    utc_now,
)
from app.services.priority_service import build_request_view
from app.services.water_service import build_city_snapshot, build_reading_views
from app.services.weather_service import get_weather

from . import bp


def _request_for_city(request_id: int) -> WaterRequest:
    item = db.session.execute(
        select(WaterRequest)
        .join(User, WaterRequest.user_id == User.id)
        .where(
            WaterRequest.id == request_id,
            User.city_id == g.user.city_id,
        )
    ).scalar_one_or_none()
    if item is None:
        abort(404)
    return item


def _alert_for_city(alert_id: int) -> Alert:
    item = db.session.execute(
        select(Alert).where(
            Alert.id == alert_id,
            Alert.city_id == g.user.city_id,
        )
    ).scalar_one_or_none()
    if item is None:
        abort(404)
    return item


def _request_query(status: RequestStatus | None = None):
    statement = (
        select(WaterRequest)
        .join(User, WaterRequest.user_id == User.id)
        .where(User.city_id == g.user.city_id)
    )
    if status is not None:
        statement = statement.where(WaterRequest.status == status)
    return statement.order_by(
        WaterRequest.priority_score.desc(),
        WaterRequest.created_at.asc(),
    )


def _active_alerts():
    items = db.session.execute(
        select(Alert)
        .where(Alert.city_id == g.user.city_id, Alert.active.is_(True))
        .order_by(Alert.created_at.desc())
    ).scalars().all()
    return [_alert_view(item) for item in items]


def _alert_view(item: Alert) -> dict:
    return {
        "id": item.id,
        "title": item.title,
        "message": item.message,
        "severity": item.severity.label,
        "severity_slug": item.severity.value,
        "alert_type": item.alert_type.label,
        "alert_type_slug": item.alert_type.value,
        "active": item.active,
        "created_at": item.created_at,
        "created_display": item.created_at.strftime("%b %d, %Y"),
    }


def _parse_partial_amount(raw_value: str) -> Decimal | None:
    try:
        value = Decimal(raw_value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None
    if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -2:
        return None
    return value.quantize(Decimal("0.01"))


@bp.get("/dashboard")
@official_required
def dashboard():
    city = g.user.city
    weather = get_weather(city)
    water_summary = build_city_snapshot(city, weather)
    pending_models = db.session.execute(
        _request_query(RequestStatus.PENDING)
    ).scalars().all()
    request_views = [build_request_view(item) for item in pending_models]
    critical_requests = [item for item in request_views if item["is_essential"]]
    alerts = _active_alerts()
    pending_volume = sum(
        (item.amount_requested for item in pending_models),
        start=Decimal("0.00"),
    )
    metrics = {
        "total_water_available": water_summary["available"],
        "total_water_available_display": water_summary["current_display"],
        "daily_consumption": water_summary["daily_consumption"],
        "daily_consumption_display": water_summary["daily_consumption_display"],
        "days_remaining": water_summary["days_remaining"],
        "pending_requests": len(pending_models),
        "pending_volume": pending_volume,
        "pending_volume_display": f"{pending_volume:,.0f} gal requested",
        "critical_requests": len(critical_requests),
        "critical_requests_display": (
            f"{len(critical_requests)} essential facility request"
            f"{'s' if len(critical_requests) != 1 else ''}"
        ),
    }
    return render_template(
        "official/dashboard.html",
        city=city,
        user=g.user,
        water_summary=water_summary,
        water=water_summary,
        snapshot=water_summary,
        metrics=metrics,
        sources=water_summary["sources"],
        weather=weather,
        alerts=alerts,
        requests=request_views,
        critical_requests=critical_requests,
        essential_requests=critical_requests,
    )


@bp.get("/requests", endpoint="requests")
@official_required
def request_queue():
    status_raw = normalize_choice(request.args.get("status", ""))
    urgency_raw = normalize_choice(request.args.get("urgency", ""))
    status_filter = None
    urgency_filter = None
    if status_raw:
        try:
            status_filter = RequestStatus(status_raw)
        except ValueError:
            abort(400, description="Unknown request status filter.")
    if urgency_raw:
        try:
            urgency_filter = RequestUrgency(urgency_raw)
        except ValueError:
            abort(400, description="Unknown urgency filter.")

    statement = _request_query(status_filter)
    if urgency_filter is not None:
        statement = statement.where(WaterRequest.urgency == urgency_filter)
    request_models = db.session.execute(statement).scalars().all()
    return render_template(
        "official/requests.html",
        city=g.user.city,
        requests=[build_request_view(item) for item in request_models],
        status_filter=status_raw,
        urgency_filter=urgency_raw,
        status_choices=list(RequestStatus),
        urgency_choices=list(RequestUrgency),
    )


@bp.get("/request/<int:request_id>")
@official_required
def request_detail(request_id: int):
    request_model = _request_for_city(request_id)
    return render_template(
        "official/request_detail.html",
        city=g.user.city,
        request_item=build_request_view(request_model),
        decision_choices=(
            RequestStatus.APPROVED,
            RequestStatus.PARTIALLY_APPROVED,
            RequestStatus.DENIED,
        ),
    )


@bp.post("/request/<int:request_id>/decision")
@official_required
def review_request(request_id: int):
    request_model = _request_for_city(request_id)
    decision_raw = normalize_choice(
        request.form.get("decision") or request.form.get("status") or ""
    )
    response = (
        request.form.get("official_response")
        or request.form.get("response")
        or ""
    ).strip()
    valid_decisions = {
        RequestStatus.APPROVED,
        RequestStatus.PARTIALLY_APPROVED,
        RequestStatus.DENIED,
    }
    errors = []
    try:
        decision = RequestStatus(decision_raw)
    except ValueError:
        decision = None
        errors.append("Choose approve, partially approve, or deny.")

    approved_amount = None
    if decision == RequestStatus.APPROVED:
        approved_amount = request_model.amount_requested
    elif decision == RequestStatus.DENIED:
        approved_amount = Decimal("0.00")
    elif decision == RequestStatus.PARTIALLY_APPROVED:
        approved_amount = _parse_partial_amount(
            request.form.get("amount_approved", "")
        )
        if approved_amount is None or approved_amount >= request_model.amount_requested:
            errors.append(
                "A partial approval must be greater than zero and less than the requested amount."
            )

    if decision is not None and decision not in valid_decisions:
        errors.append("Choose a valid review decision.")
    if len(response) > 1_500:
        errors.append("The response must be 1,500 characters or fewer.")

    if errors:
        for error in errors:
            flash(error, "error")
        return redirect(url_for("official.request_detail", request_id=request_id))

    request_model.status = decision
    request_model.amount_approved = approved_amount
    request_model.official_response = response or None
    request_model.reviewed_at = utc_now()
    request_model.reviewed_by_id = g.user.id
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        flash("The decision could not be saved. Please try again.", "error")
    else:
        flash(
            f"Request HW-{1000 + request_model.id} marked {decision.label}.",
            "success",
        )
    return redirect(url_for("official.request_detail", request_id=request_id))


@bp.route("/alerts", methods=["GET", "POST"])
@official_required
def alerts():
    if request.method == "POST":
        title = " ".join(request.form.get("title", "").split())
        message = request.form.get("message", "").strip()
        severity_raw = normalize_choice(request.form.get("severity", ""))
        type_raw = normalize_choice(
            request.form.get("alert_type") or request.form.get("type") or ""
        )
        errors = []
        try:
            severity = AlertSeverity(severity_raw)
        except ValueError:
            severity = None
            errors.append("Choose a valid alert severity.")
        try:
            alert_type = AlertType(type_raw)
        except ValueError:
            alert_type = None
            errors.append("Choose a valid alert type.")
        if len(title) < 3 or len(title) > 160:
            errors.append("Title must be between 3 and 160 characters.")
        if len(message) < 10 or len(message) > 1_500:
            errors.append("Message must be between 10 and 1,500 characters.")

        if not errors:
            alert = Alert(
                city_id=g.user.city_id,
                title=title,
                message=message,
                severity=severity,
                alert_type=alert_type,
                active=True,
            )
            db.session.add(alert)
            try:
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                flash("The alert could not be published. Please try again.", "error")
            else:
                flash("The community alert is now active.", "success")
                return redirect(url_for("official.alerts"))
        else:
            for error in errors:
                flash(error, "error")

    alert_models = db.session.execute(
        select(Alert)
        .where(Alert.city_id == g.user.city_id)
        .order_by(Alert.active.desc(), Alert.created_at.desc())
    ).scalars().all()
    return render_template(
        "official/alerts.html",
        city=g.user.city,
        alerts=[_alert_view(item) for item in alert_models],
        severity_choices=list(AlertSeverity),
        alert_type_choices=list(AlertType),
        severity_options=[(choice.value, choice.label) for choice in AlertSeverity],
        alert_type_options=[(choice.value, choice.label) for choice in AlertType],
    )


# Compatibility endpoint for templates that post alert creation separately.
bp.add_url_rule(
    "/alerts",
    endpoint="create_alert",
    view_func=alerts,
    methods=["POST"],
)


@bp.post("/alerts/<int:alert_id>/toggle")
@official_required
def toggle_alert(alert_id: int):
    alert = _alert_for_city(alert_id)
    alert.active = not alert.active
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        flash("The alert status could not be updated.", "error")
    else:
        flash("Alert activated." if alert.active else "Alert archived.", "success")
    return redirect(url_for("official.alerts"))


@bp.get("/water")
@official_required
def water():
    city = g.user.city
    weather = get_weather(city)
    water_summary = build_city_snapshot(city, weather)
    return render_template(
        "official/water.html",
        city=city,
        water_summary=water_summary,
        water=water_summary,
        snapshot=water_summary,
        sources=water_summary["sources"],
        readings=build_reading_views(city),
        weather=weather,
    )
