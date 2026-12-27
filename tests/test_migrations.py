import sqlalchemy as sa

from app.extensions import db
from app.migrations import migrate

# The metadata columns every node carries since the Mi Vida release.
METADATA_COLUMNS = (
    "type",
    "checked",
    "due_date",
    "metric",
    "frequency",
    "selected",
    "note",
    "url",
    "attachment",
    "image",
    "font_size",
    "font_weight",
    "relation_to",
    "relation_label",
)

# A ``nodes`` table as it looked before the metadata columns existed.
OLD_NODES_TABLE = """
CREATE TABLE nodes (
    id INTEGER NOT NULL PRIMARY KEY,
    map_id INTEGER NOT NULL,
    parent_id INTEGER,
    text VARCHAR(500) NOT NULL,
    color VARCHAR(32) NOT NULL,
    text_color VARCHAR(32) NOT NULL,
    edge_color VARCHAR(32) NOT NULL,
    pos_x FLOAT NOT NULL,
    pos_y FLOAT NOT NULL,
    pinned BOOLEAN NOT NULL,
    side INTEGER NOT NULL,
    y_offset FLOAT NOT NULL,
    collapsed BOOLEAN NOT NULL,
    sort_order INTEGER NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
)
"""


def _recreate_the_old_nodes_table(app):
    """Replace the ``nodes`` table with the old schema and one legacy row."""
    with app.app_context():
        with db.engine.begin() as connection:
            connection.execute(sa.text("DROP TABLE nodes"))
            connection.execute(sa.text(OLD_NODES_TABLE))
            connection.execute(
                sa.text(
                    "INSERT INTO nodes (id, map_id, text, color, text_color, edge_color,"
                    " pos_x, pos_y, pinned, side, y_offset, collapsed, sort_order,"
                    " created_at, updated_at) VALUES (1, 1, 'Legacy node', '#FFFFFF',"
                    " '#1F2933', '#9AA5B1', 0.0, 0.0, 0, 0, 0.0, 0, 0,"
                    " '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
                )
            )


def _columns(app):
    inspector = sa.inspect(db.engine)
    return {column["name"] for column in inspector.get_columns("nodes")}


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


def test_migrate_adds_every_metadata_column_to_an_old_table(app):
    _recreate_the_old_nodes_table(app)

    with app.app_context():
        applied = migrate()

        for name in METADATA_COLUMNS:
            assert name in _columns(app)
        assert len(applied) == len(METADATA_COLUMNS)


def test_migrate_keeps_the_rows_of_an_old_table(app):
    _recreate_the_old_nodes_table(app)

    with app.app_context():
        migrate()

        with db.engine.begin() as connection:
            row = connection.execute(
                sa.text("SELECT text, color FROM nodes WHERE id = 1")
            ).fetchone()

        assert row[0] == "Legacy node"
        assert row[1] == "#FFFFFF"


def test_migrate_gives_the_new_columns_their_defaults(app):
    _recreate_the_old_nodes_table(app)

    with app.app_context():
        migrate()

        with db.engine.begin() as connection:
            row = connection.execute(
                sa.text(
                    "SELECT type, checked, due_date, metric, frequency, selected, note,"
                    " url, attachment, image, font_size, font_weight, relation_to,"
                    " relation_label FROM nodes WHERE id = 1"
                )
            ).fetchone()

        assert row[0] == ""
        assert not row[1]
        assert row[2] == ""
        assert row[3] == ""
        assert row[4] == ""
        assert not row[5]
        assert row[6] == ""
        assert row[7] == ""
        assert row[8] == ""
        assert row[9] == ""
        assert row[10] == 0.0
        assert row[11] == 0
        assert row[12] is None
        assert row[13] == ""


def test_migrate_is_idempotent(app):
    _recreate_the_old_nodes_table(app)

    with app.app_context():
        first = migrate()
        second = migrate()

        assert len(first) == len(METADATA_COLUMNS)
        assert second == []
        for name in METADATA_COLUMNS:
            assert name in _columns(app)
