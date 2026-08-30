"""Citizen dashboard and water-request workflow."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from flask import abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.constants import MAX_REQUEST_GALLONS, normalize_choice
from app.decorators import citizen_required
from app.extensions import db
from app.models import (
    Alert,
    RequestReason,
    RequestStatus,
    RequestUrgency,
    WaterRequest,
)
from app.services.priority_service import (
    build_request_view,
    calculate_for_request,
)
from app.services.water_service import build_city_snapshot
from app.services.weather_service import get_weather

from . import bp


def _parse_amount(raw_value: str) -> Decimal | None:
    try:
        amount = Decimal(raw_value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None
    if not amount.is_finite() or amount <= 0 or amount > MAX_REQUEST_GALLONS:
        return None
    if amount.as_tuple().exponent < -2:
        return None
    return amount.quantize(Decimal("0.01"))


def _guidance_for(status: str) -> list[str]:
    first = {
        "normal": "Continue using water thoughtfully and avoid unnecessary waste.",
        "watch": "Limit avoidable outdoor watering while local conditions are monitored.",
        "conservation": "Pause non-essential outdoor watering during conservation status.",
        "critical": "Use water only for essential health and safety needs.",
    }.get(status, "Use water thoughtfully and follow current community guidance.")
    return [
        first,
        "Run dishwashers and washing machines only with full loads.",
        "Report visible leaks promptly to local services.",
    ]


def _active_alerts(city_id: int):
    items = db.session.execute(
        select(Alert)
        .where(Alert.city_id == city_id, Alert.active.is_(True))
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


def _user_requests(user_id: int):
    return db.session.execute(
        select(WaterRequest)
        .where(WaterRequest.user_id == user_id)
        .order_by(WaterRequest.created_at.desc())
    ).scalars().all()


@bp.get("/dashboard")
@citizen_required
def dashboard():
    city = g.user.city
    weather = get_weather(city)
    water_summary = build_city_snapshot(city, weather)
    request_models = _user_requests(g.user.id)
    request_views = [build_request_view(item) for item in request_models]
    alerts = _active_alerts(city.id)
    pending_count = sum(
        item.status == RequestStatus.PENDING for item in request_models
    )
    metrics = {
        "daily_consumption": water_summary["daily_consumption"],
        "daily_consumption_display": water_summary["daily_consumption_display"],
        "pending_requests": pending_count,
    }
    return render_template(
        "citizen/dashboard.html",
        city=city,
        user=g.user,
        water_summary=water_summary,
        water=water_summary,
        snapshot=water_summary,
        metrics=metrics,
        sources=water_summary["sources"],
        weather=weather,
        alerts=alerts,
        requests=request_views[:6],
        guidance=_guidance_for(water_summary["status"]),
        guidance_message=water_summary["public_message"],
    )


@bp.route("/request", methods=["GET", "POST"])
@citizen_required
def create_request():
    reason_choices = list(RequestReason)
    urgency_choices = list(RequestUrgency)

    if request.method == "POST":
        amount = _parse_amount(request.form.get("amount_requested", ""))
        category_raw = normalize_choice(
            request.form.get("reason_category")
            or request.form.get("reason")
            or ""
        )
        details = (
            request.form.get("reason_details")
            or request.form.get("details")
            or ""
        ).strip()
        urgency_raw = normalize_choice(request.form.get("urgency", ""))
        errors = []

        try:
            reason_category = RequestReason(category_raw)
        except ValueError:
            reason_category = None
            errors.append("Choose a valid reason for the request.")
        try:
            urgency = RequestUrgency(urgency_raw)
        except ValueError:
            urgency = None
            errors.append("Choose a valid urgency level.")
        if amount is None:
            errors.append(
                f"Enter an amount between 0 and {MAX_REQUEST_GALLONS:,} gallons, using at most two decimals."
            )
        if len(details) < 10 or len(details) > 1_500:
            errors.append("Explain the need in 10 to 1,500 characters.")

        if not errors:
            city = g.user.city
            weather = get_weather(city)
            water_summary = build_city_snapshot(city, weather)
            recommendation = calculate_for_request(
                user=g.user,
                amount_requested=amount,
                urgency=urgency,
                reason_category=reason_category,
                water_snapshot=water_summary,
                weather_snapshot=weather,
            )
            water_request = WaterRequest(
                user_id=g.user.id,
                amount_requested=amount,
                reason_category=reason_category,
                reason=details,
                urgency=urgency,
                priority_score=recommendation["score"],
                priority_breakdown=recommendation["factors"],
                status=RequestStatus.PENDING,
            )
            db.session.add(water_request)
            try:
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                flash("We could not submit your request. Please try again.", "error")
            else:
                display_id = f"HW-{1000 + water_request.id}"
                flash(
                    f"Request {display_id} received. Estimated priority: {recommendation['label'].upper()}.",
                    "success",
                )
                return redirect(
                    url_for(
                        "citizen.request_detail",
                        request_id=water_request.id,
                        created=1,
                    )
                )
        else:
            for error in errors:
                flash(error, "error")

    return render_template(
        "citizen/request_form.html",
        reason_choices=reason_choices,
        urgency_choices=urgency_choices,
        reason_options=[(choice.value, choice.label) for choice in reason_choices],
        urgency_options=[(choice.value, choice.label) for choice in urgency_choices],
        max_request_gallons=MAX_REQUEST_GALLONS,
    )


# A descriptive compatibility endpoint for links authored before the final name.
bp.add_url_rule(
    "/request",
    endpoint="request_water",
    view_func=create_request,
    methods=["GET", "POST"],
)


@bp.get("/requests", endpoint="requests")
@citizen_required
def request_history():
    request_views = [build_request_view(item) for item in _user_requests(g.user.id)]
    return render_template(
        "citizen/requests.html",
        city=g.user.city,
        user=g.user,
        requests=request_views,
    )


@bp.get("/request/<int:request_id>")
@citizen_required
def request_detail(request_id: int):
    request_model = db.session.execute(
        select(WaterRequest).where(
            WaterRequest.id == request_id,
            WaterRequest.user_id == g.user.id,
        )
    ).scalar_one_or_none()
    if request_model is None:
        abort(404)
    return render_template(
        "citizen/request_detail.html",
        city=g.user.city,
        user=g.user,
        request_item=build_request_view(request_model),
        created=request.args.get("created") == "1",
    )
