"""Application factory."""

from __future__ import annotations

import hmac
import logging
import sys
import time
from uuid import uuid4

from flask import Flask, current_app, jsonify, render_template, request
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import HTTPException

from .api import bp as api_bp
from .cli import create_schema_command, seed_mi_vida
from .config import default_config
from .extensions import db
from .migrations import migrate
from .views import bp as views_bp

AUTH_USERNAME = "user"
AUTH_REALM = 'Basic realm="lob-mindmap"'

# How many times the schema creation is retried and how long it waits
# between two attempts.
SCHEMA_ATTEMPTS = 12
SCHEMA_RETRY_SECONDS = 0.5

# MySQL refuses to touch a table while another connection is changing its
# definition. The message says so: "Table 'x' was skipped since its
# definition is being modified by concurrent DDL statement" (error 1684).
CONCURRENT_DDL_MARKERS = ("1684", "concurrent DDL")


def create_schema(app: Flask) -> None:
    """Create the tables and the migrations of the database.

    The application never calls this on its own: the schema is migrated by
    hand (``flask create-schema`` or ``docker/create_schema.py``), because a
    server that changes the shape of the database on every boot is a
    production accident waiting to happen.

    Several workers can still run it at the same time, and each of them
    wants to create the same table. MySQL answers that with the error 1684,
    because the table is being modified by a concurrent DDL statement. The
    worker waits and tries again: the other worker is creating the very same
    table.
    """
    for attempt in range(SCHEMA_ATTEMPTS):
        try:
            db.create_all()
            migrate()
            return
        except OperationalError as exc:
            message = str(exc)
            if not any(marker in message for marker in CONCURRENT_DDL_MARKERS):
                raise
            if attempt == SCHEMA_ATTEMPTS - 1:
                raise
            time.sleep(SCHEMA_RETRY_SECONDS)


class _CurrentStdoutHandler(logging.StreamHandler):
    """A handler that always writes to the current standard output.

    The stream is resolved when the message is written, so the logs follow
    the output of the process even when something replaces it.
    """

    def __init__(self) -> None:
        super().__init__()

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, value) -> None:  # pragma: no cover - the stream is fixed
        pass


def configure_logging(app: Flask) -> None:
    """Send the logs of the application to the standard output.

    A WSGI server captures what the application writes, so every error ends
    up in ``docker logs`` (or in the log file of the server).
    """
    handler = _CurrentStdoutHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.INFO)


def _error_response(status: int, message: str, error_id: str):
    """Answer an error: JSON for the API, a page for the browser."""
    if request.path.startswith("/api/"):
        return jsonify({"error": message, "status": status, "id": error_id}), status
    return (
        render_template("error.html", status=status, message=message, error_id=error_id),
        status,
    )


def register_error_handlers(app: Flask) -> None:
    """Map every error, so nothing disappears without a trace.

    The traceback goes to the log (with an id that is also shown to the
    user), and the answer keeps the status of the error.
    """

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        app.logger.warning(
            "%s %s -> %s (%s)",
            request.method,
            request.path,
            error.code,
            error.description,
        )
        return _error_response(error.code or 500, error.description or "", "")

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        error_id = uuid4().hex[:8]
        app.logger.exception(
            "Unhandled error [%s] on %s %s: %s",
            error_id,
            request.method,
            request.path,
            error,
        )
        return _error_response(500, f"{error}", error_id)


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
    app.cli.add_command(create_schema_command)
    app.before_request(_enforce_app_password)
    configure_logging(app)
    register_error_handlers(app)

    # The schema is NOT created here: the database is migrated by hand
    # (``flask create-schema``), so a server never changes the shape of the
    # database on its own.
    return app
