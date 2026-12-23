"""Shared Flask extension objects."""

from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for every model in the application."""


db = None  # type: ignore[assignment]  # replaced below, kept for linters


from flask_sqlalchemy import SQLAlchemy  # noqa: E402  (needs Base)

db = SQLAlchemy(model_class=Base)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
    """SQLite ignores foreign keys unless the pragma is enabled per connection.

    Enabling it keeps ``ON DELETE CASCADE`` behaviour identical between
    SQLite and MySQL.
    """
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
