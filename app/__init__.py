"""HappyWater application factory."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask

from config import get_config

from .extensions import db


def create_app(
    config_object: str | Mapping[str, Any] | object | None = None,
) -> Flask:
    """Create and configure a HappyWater application instance."""

    app = Flask(__name__, instance_relative_config=True)

    if isinstance(config_object, str) or config_object is None:
        app.config.from_object(get_config(config_object))
    elif isinstance(config_object, Mapping):
        app.config.from_object(get_config())
        app.config.from_mapping(config_object)
    else:
        app.config.from_object(config_object)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)

    # Import models after initializing the extension so SQLAlchemy discovers
    # every table without creating the database as an import side effect.
    from . import models  # noqa: F401

    _register_blueprints(app)

    return app


def _register_blueprints(app: Flask) -> None:
    """Register each feature package with its public URL contract."""

    from .auth import bp as auth_bp
    from .citizen import bp as citizen_bp
    from .main import bp as main_bp
    from .official import bp as official_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(citizen_bp, url_prefix="/citizen")
    app.register_blueprint(official_bp, url_prefix="/official")
