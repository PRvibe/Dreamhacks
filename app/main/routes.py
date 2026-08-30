"""Public pages and application-wide request/template hooks."""

from __future__ import annotations

from datetime import datetime
from flask import g, render_template, request, session

from app.extensions import db
from app.models import User
from app.security import generate_csrf_token, validate_csrf
from app.services.priority_service import get_priority_label

from . import bp


@bp.before_app_request
def load_logged_in_user() -> None:
    """Resolve the signed-in account once for every request."""

    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id is not None else None
    if user_id is not None and g.user is None:
        session.pop("user_id", None)


@bp.before_app_request
def protect_unsafe_requests() -> None:
    """Require a session-bound token on all state-changing browser requests."""

    if request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        validate_csrf()


def _enum_label(value) -> str:
    label = getattr(value, "label", None)
    if label:
        return str(label)
    raw = str(getattr(value, "value", value or ""))
    return raw.replace("_", " ").title()


def _format_gallons(value, compact: bool = True) -> str:
    try:
        gallons = float(value or 0)
    except (TypeError, ValueError, ArithmeticError):
        gallons = 0.0

    absolute = abs(gallons)
    if compact and absolute >= 1_000_000:
        text = f"{gallons / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    elif compact and absolute >= 1_000:
        text = f"{gallons / 1_000:.1f}".rstrip("0").rstrip(".") + "k"
    else:
        text = f"{gallons:,.0f}" if gallons == int(gallons) else f"{gallons:,.2f}"
    return f"{text} gal"


@bp.app_context_processor
def inject_template_globals():
    return {
        "csrf_token": generate_csrf_token,
        "current_user": getattr(g, "user", None),
        "current_year": datetime.now().year,
        "priority_label": get_priority_label,
    }


@bp.app_template_filter("enum_label")
def enum_label_filter(value) -> str:
    return _enum_label(value)


@bp.app_template_filter("gallons")
def gallons_filter(value) -> str:
    return _format_gallons(value)


@bp.app_template_filter("datetime_short")
def datetime_short_filter(value) -> str:
    if not value:
        return "—"
    return value.strftime("%b %d, %Y · %I:%M %p")


@bp.get("/")
def index():
    return render_template("landing.html")


# Keep both intuitive endpoint names available to templates and external links.
bp.add_url_rule("/", endpoint="landing", view_func=index, methods=["GET"])


@bp.app_errorhandler(400)
def bad_request(error):
    return render_template("errors/400.html", error=error), 400


@bp.app_errorhandler(403)
def forbidden(error):
    return render_template("errors/403.html", error=error), 403


@bp.app_errorhandler(404)
def not_found(error):
    return render_template("errors/404.html", error=error), 404


@bp.app_errorhandler(500)
def server_error(error):
    db.session.rollback()
    return render_template("errors/500.html", error=error), 500
