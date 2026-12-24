import sqlalchemy as sa

from app.extensions import db
from app.migrations import migrate


def test_migrate_adds_the_pinned_column_to_an_existing_table(app):
    with app.app_context():
        with db.engine.begin() as connection:
            connection.execute(sa.text("ALTER TABLE nodes DROP COLUMN pinned"))

        inspector = sa.inspect(db.engine)
        columns = {column["name"] for column in inspector.get_columns("nodes")}
        assert "pinned" not in columns

        applied = migrate()

        inspector = sa.inspect(db.engine)
        columns = {column["name"] for column in inspector.get_columns("nodes")}
        assert "pinned" in columns
        assert len(applied) == 1


def test_migrate_is_a_no_op_when_the_column_exists(app):
    with app.app_context():
        assert migrate() == []
