"""Tests for the global error mapping: nothing disappears without a trace."""

from __future__ import annotations

import logging

import pytest

from app import create_app
from app.extensions import db as _db


@pytest.fixture()
def application(tmp_path):
    """An application with its own database."""
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'errors.db'}",
        }
    )
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()


def _failing_routes(app):
    """Three routes that always fail: a page, an API endpoint and a 404."""

    @app.route("/boom")
    def boom():
        raise RuntimeError("the page exploded")

    @app.route("/api/boom")
    def api_boom():
        raise RuntimeError("the endpoint exploded")

    @app.route("/missing")
    def missing():
        from werkzeug.exceptions import NotFound

        raise NotFound()

    return app


def test_an_unexpected_error_is_answered_and_logged(application, caplog):
    _failing_routes(application)
    client = application.test_client()

    with caplog.at_level(logging.ERROR):
        response = client.get("/boom")

    assert response.status_code == 500
    assert b"the page exploded" in response.data
    # The traceback reaches the log: that is where the user looks for it.
    assert "the page exploded" in caplog.text
    assert "Traceback" in caplog.text
    assert "Unhandled error" in caplog.text


def test_the_api_answers_with_json_and_the_id_of_the_error(application, caplog):
    _failing_routes(application)
    client = application.test_client()

    with caplog.at_level(logging.ERROR):
        response = client.get("/api/boom")

    assert response.status_code == 500
    payload = response.get_json()
    assert payload["status"] == 500
    assert "the endpoint exploded" in payload["error"]
    assert payload["id"]
    # The id is the one that was written to the log.
    assert payload["id"] in caplog.text


def test_a_missing_page_keeps_its_status(application, caplog):
    _failing_routes(application)
    client = application.test_client()

    with caplog.at_level(logging.WARNING):
        response = client.get("/missing")

    assert response.status_code == 404
    assert "404" in caplog.text


def test_the_logs_go_to_the_standard_output(application, capsys):
    _failing_routes(application)
    client = application.test_client()

    client.get("/boom")

    printed = capsys.readouterr().out
    assert "the page exploded" in printed
