"""Authentication and role guards shared by the application blueprints."""

from __future__ import annotations

from functools import wraps

from flask import abort, flash, g, redirect, request, url_for

from app.constants import ROLE_CITIZEN, ROLE_OFFICIAL


def _role_value(user) -> str | None:
    role = getattr(user, "role", None)
    return getattr(role, "value", role)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if getattr(g, "user", None) is None:
            flash("Please sign in to continue.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def role_required(required_role: str):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped_view(*args, **kwargs):
            if _role_value(g.user) != required_role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


citizen_required = role_required(ROLE_CITIZEN)
official_required = role_required(ROLE_OFFICIAL)
