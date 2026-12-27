import pytest

from app import create_app
from app.extensions import db as _db


@pytest.fixture()
def app(monkeypatch):
    """Application bound to an isolated in-memory SQLite database."""
    # The optional app password stays off for the tests that do not ask for it.
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SECRET_KEY": "test-secret",
        }
    )
    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db_session(app):
    with app.app_context():
        yield _db.session
        _db.session.remove()


@pytest.fixture()
def sample_map(db_session):
    """A map with a root, one child and one grandchild."""
    from app import services

    mind_map = services.create_map("Test map")
    root_id = services.root_node(mind_map).id
    child = services.create_node(mind_map, {"parent_id": root_id, "text": "Child"})
    services.create_node(mind_map, {"parent_id": child.id, "text": "Grandchild"})
    db_session.expire_all()
    return mind_map
