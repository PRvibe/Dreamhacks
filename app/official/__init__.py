from flask import Blueprint

bp = Blueprint("official", __name__)

from app.official import routes  # noqa: E402, F401
