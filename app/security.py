"""Small, dependency-free CSRF protection for the server-rendered forms."""

from __future__ import annotations

import hmac
import secrets

from flask import abort, request, session


CSRF_SESSION_KEY = "_csrf_token"


def generate_csrf_token() -> str:
    """Return the current session's token, creating one when necessary."""

    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def validate_csrf() -> None:
    """Reject an unsafe request whose form/header token is absent or invalid."""

    expected = session.get(CSRF_SESSION_KEY)
    supplied = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not expected or not supplied or not hmac.compare_digest(str(expected), str(supplied)):
        abort(400, description="Your form session expired. Please refresh and try again.")
