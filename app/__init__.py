"""Application factory."""

from __future__ import annotations

from flask import Flask

from .api import bp as api_bp
from .config import default_config
from .extensions import db
from .migrations import migrate
from .views import bp as views_bp


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(default_config())
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    with app.app_context():
        db.create_all()
        migrate()

    return app
