"""Tiny schema migrations.

SQLite and MySQL both refuse to add a column to an existing table through
``create_all()``, so new columns are added here with a plain ``ALTER TABLE``.
The check is cheap and runs once per boot.
"""

from __future__ import annotations

import sqlalchemy as sa

from .extensions import db

# column name -> portable DDL type (both SQLite and MySQL accept BOOLEAN)
NODE_COLUMNS = {
    "pinned": "BOOLEAN",
    "side": "INTEGER",
    "y_offset": "FLOAT",
}


def _columns_of(table: str) -> set[str]:
    inspector = sa.inspect(db.engine)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def migrate() -> list[str]:
    """Add any missing column. Returns the list of applied statements."""
    applied: list[str] = []
    existing = _columns_of("nodes")
    if not existing:
        return applied
    for name, column_type in NODE_COLUMNS.items():
        if name in existing:
            continue
        statement = f"ALTER TABLE nodes ADD COLUMN {name} {column_type} NOT NULL DEFAULT 0"
        with db.engine.begin() as connection:
            connection.execute(sa.text(statement))
        applied.append(statement)
    return applied
