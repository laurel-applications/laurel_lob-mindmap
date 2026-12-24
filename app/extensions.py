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
def _tune_sqlite(dbapi_connection, connection_record) -> None:
    """Make SQLite behave like MySQL and write fast on slow disks.

    - ``foreign_keys=ON``: SQLite ignores FKs by default, which would break
      the ``ON DELETE CASCADE`` behaviour shared with MySQL.
    - ``journal_mode=WAL`` + ``synchronous=NORMAL``: the default rollback
      journal fsyncs several times per commit, which costs ~85 ms on a
      network disk. WAL keeps commits in the millisecond range.
    """
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            # Several threads may write at the same time; wait instead of
            # failing with "database is locked".
            cursor.execute("PRAGMA busy_timeout=5000")
        except Exception:  # pragma: no cover - unsupported filesystem
            pass
        finally:
            cursor.close()
