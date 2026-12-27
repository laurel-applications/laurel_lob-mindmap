"""Tiny schema migrations.

SQLite and MySQL both refuse to add a column to an existing table through
``create_all()``, so new columns are added here with a plain ``ALTER TABLE``.
The check is cheap and runs once per boot.

Only portable types are used (``VARCHAR``, ``TEXT``, ``INTEGER``, ``FLOAT``
and ``BOOLEAN``): the same statement has to work on SQLite and on MySQL.
"""

from __future__ import annotations

import sqlalchemy as sa

from .extensions import db

# column name -> (portable DDL type, default clause)
#
# The default clause is what makes the statement work on a table that already
# holds rows: a string column needs an empty string, a number needs a zero and
# a nullable column needs no default at all.
NODE_COLUMNS: dict[str, tuple[str, str]] = {
    "pinned": ("BOOLEAN", "NOT NULL DEFAULT 0"),
    "side": ("INTEGER", "NOT NULL DEFAULT 0"),
    "y_offset": ("FLOAT", "NOT NULL DEFAULT 0"),
    "type": ("VARCHAR(16)", "NOT NULL DEFAULT ''"),
    "checked": ("BOOLEAN", "NOT NULL DEFAULT 0"),
    "due_date": ("VARCHAR(32)", "NOT NULL DEFAULT ''"),
    "metric": ("VARCHAR(255)", "NOT NULL DEFAULT ''"),
    "frequency": ("VARCHAR(16)", "NOT NULL DEFAULT ''"),
    "selected": ("BOOLEAN", "NOT NULL DEFAULT 0"),
    "note": ("VARCHAR(1000)", "NOT NULL DEFAULT ''"),
    "url": ("VARCHAR(500)", "NOT NULL DEFAULT ''"),
    "attachment": ("VARCHAR(500)", "NOT NULL DEFAULT ''"),
    "image": ("VARCHAR(500)", "NOT NULL DEFAULT ''"),
    "font_size": ("FLOAT", "NOT NULL DEFAULT 0"),
    "font_weight": ("INTEGER", "NOT NULL DEFAULT 0"),
    "relation_to": ("INTEGER", ""),
    "relation_label": ("VARCHAR(120)", "NOT NULL DEFAULT ''"),
}


def _columns_of(table: str) -> set[str]:
    inspector = sa.inspect(db.engine)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _add_column(name: str, column_type: str, default_clause: str) -> str:
    statement = f"ALTER TABLE nodes ADD COLUMN {name} {column_type}"
    if default_clause:
        statement = f"{statement} {default_clause}"
    with db.engine.begin() as connection:
        connection.execute(sa.text(statement))
    return statement


def migrate() -> list[str]:
    """Add any missing column. Returns the list of applied statements."""
    applied: list[str] = []
    existing = _columns_of("nodes")
    if not existing:
        return applied
    for name, (column_type, default_clause) in NODE_COLUMNS.items():
        if name in existing:
            continue
        applied.append(_add_column(name, column_type, default_clause))
    return applied
