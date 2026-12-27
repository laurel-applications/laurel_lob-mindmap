"""Application factory."""

from __future__ import annotations

import hmac

from flask import Flask, current_app, jsonify, request

from .api import bp as api_bp
from .cli import seed_mi_vida
from .config import default_config
from .extensions import db
from .migrations import migrate
from .views import bp as views_bp

AUTH_USERNAME = "user"
AUTH_REALM = 'Basic realm="lob-mindmap"'


def _enforce_app_password():
    """Ask for the app password when one is configured.

    The password is optional: an instance without ``APP_PASSWORD`` is open.
    An instance with one asks for the credentials on every route but the
    static files.
    """
    password = current_app.config.get("APP_PASSWORD") or ""
    if not password:
        return None
    if request.path.startswith("/static/"):
        return None
    auth = request.authorization
    username = auth.username if auth and auth.username else ""
    given = auth.password if auth and auth.password else ""
    # The comparison takes the same time for every input.
    user_ok = hmac.compare_digest(username.encode("utf-8"), AUTH_USERNAME.encode("utf-8"))
    password_ok = hmac.compare_digest(given.encode("utf-8"), password.encode("utf-8"))
    if user_ok and password_ok:
        return None
    response = jsonify(
        {"error": "authentication_required", "message": "Authentication required"}
    )
    response.status_code = 401
    response.headers["WWW-Authenticate"] = AUTH_REALM
    return response


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(default_config())
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)
    app.cli.add_command(seed_mi_vida)
    app.before_request(_enforce_app_password)

    with app.app_context():
        db.create_all()
        migrate()

    return app
