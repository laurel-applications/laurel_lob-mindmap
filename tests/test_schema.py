"""Tests for the manual migration of the database."""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db as _db


def _application(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'schema.db'}",
        }
    )


def _tables(application) -> list[str]:
    with application.app_context():
        return sa.inspect(_db.engine).get_table_names()


def test_the_application_never_migrates_the_database_on_its_own(tmp_path):
    application = _application(tmp_path)

    # Creating the application is not a migration: the database stays as it
    # was. A server that changes the shape of the database on every boot is
    # a production accident waiting to happen.
    assert _tables(application) == []


def test_the_create_schema_command_prepares_the_database(tmp_path):
    application = _application(tmp_path)

    runner = application.test_cli_runner()
    result = runner.invoke(args=["create-schema"])

    assert result.exit_code == 0, result.output
    tables = _tables(application)
    assert "mind_maps" in tables
    assert "nodes" in tables
    assert "map_comments" in tables


def test_the_create_schema_command_is_idempotent(tmp_path):
    application = _application(tmp_path)
    runner = application.test_cli_runner()

    first = runner.invoke(args=["create-schema"])
    second = runner.invoke(args=["create-schema"])

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert "mind_maps" in _tables(application)


def test_the_migration_waits_when_another_worker_is_creating_the_table(
    tmp_path, monkeypatch
):
    """MySQL refuses a table that another connection is changing (error 1684)."""
    application = _application(tmp_path)
    calls = {"count": 0}
    real_create_all = _db.create_all

    def flaky_create_all(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] < 3:
            raise OperationalError(
                "CREATE TABLE nodes (1684): Table 'mindmaps'.'nodes' was skipped "
                "since its definition is being modified by concurrent DDL statement",
                None,
                None,
            )
        return real_create_all(*args, **kwargs)

    monkeypatch.setattr(_db, "create_all", flaky_create_all)

    with application.app_context():
        from app import create_schema

        create_schema(application)

    assert calls["count"] == 3
    assert "nodes" in _tables(application)


def test_another_error_is_not_swallowed(tmp_path, monkeypatch):
    """Only the concurrent DDL is retried; the rest is a real error."""
    application = _application(tmp_path)

    def broken_create_all(*args, **kwargs):
        raise OperationalError("the disk is on fire", None, None)

    monkeypatch.setattr(_db, "create_all", broken_create_all)

    with application.app_context():
        from app import create_schema

        try:
            create_schema(application)
        except OperationalError as error:
            assert "on fire" in str(error)
        else:  # pragma: no cover - the error has to be raised
            raise AssertionError("the error was swallowed")
