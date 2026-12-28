import base64

import pytest


def _basic_auth(username="user", password="s3cret"):
    """The header of a basic authentication."""
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def _app_with(monkeypatch, password):
    """An application with its own database and the given app password."""
    from app import create_app, services
    from app.extensions import db as _db

    if password is None:
        monkeypatch.delenv("APP_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("APP_PASSWORD", password)
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SECRET_KEY": "test-secret",
        }
    )
    with application.app_context():
        _db.create_all()
        mind_map = services.create_map("Protected map")
        yield application, mind_map.id
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture()
def protected_app(monkeypatch):
    """An application whose routes are behind the app password."""
    yield from _app_with(monkeypatch, "s3cret")


@pytest.fixture()
def open_app(monkeypatch):
    """An application without an app password."""
    yield from _app_with(monkeypatch, None)


def test_the_editor_page_asks_for_the_password(protected_app):
    application, map_id = protected_app
    client = application.test_client()

    response = client.get(f"/maps/{map_id}")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == 'Basic realm="lob-mindmap"'


def test_the_editor_page_opens_with_the_password(protected_app):
    application, map_id = protected_app
    client = application.test_client()

    response = client.get(f"/maps/{map_id}", headers=_basic_auth())

    assert response.status_code == 200
    assert b'id="canvas"' in response.data


def test_the_editor_page_rejects_a_wrong_password(protected_app):
    application, map_id = protected_app
    client = application.test_client()

    response = client.get(f"/maps/{map_id}", headers=_basic_auth(password="wrong"))

    assert response.status_code == 401


def test_the_editor_page_rejects_a_wrong_user(protected_app):
    application, map_id = protected_app
    client = application.test_client()

    response = client.get(f"/maps/{map_id}", headers=_basic_auth(username="root"))

    assert response.status_code == 401


def test_the_api_asks_for_the_password(protected_app):
    application, _ = protected_app
    client = application.test_client()

    response = client.get("/api/maps")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == 'Basic realm="lob-mindmap"'

    response = client.get("/api/maps", headers=_basic_auth())

    assert response.status_code == 200


def test_the_static_files_stay_public(protected_app):
    application, _ = protected_app
    client = application.test_client()

    assert client.get("/static/css/app.css").status_code == 200


def test_without_a_password_the_editor_page_is_open(open_app):
    application, map_id = open_app
    client = application.test_client()

    response = client.get(f"/maps/{map_id}")

    assert response.status_code == 200
    assert "WWW-Authenticate" not in response.headers


def test_index_lists_existing_maps(client, sample_map):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Test map" in response.data


def test_index_without_maps(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"No maps yet" in response.data


def test_index_shows_how_many_nodes_each_map_has(client, sample_map):
    response = client.get("/")

    assert response.status_code == 200
    # The sample map holds a root, a child and a grandchild.
    assert b"3 nodes" in response.data


def test_editor_page_renders_the_canvas(client, sample_map):
    response = client.get(f"/maps/{sample_map.id}")

    assert response.status_code == 200
    assert b'id="canvas"' in response.data
    assert b"editor.js" in response.data
    assert str(sample_map.id).encode() in response.data


def test_editor_page_of_an_unknown_map_returns_404(client):
    response = client.get("/maps/4242")

    assert response.status_code == 404
    assert b"Map not found" in response.data


def test_create_map_from_the_form(client):
    response = client.post("/maps", data={"title": "From form"})

    assert response.status_code == 302
    assert "/maps/" in response.headers["Location"]
    assert client.get(response.headers["Location"]).status_code == 200


def test_create_map_without_a_title_uses_the_default(client):
    response = client.post("/maps", data={"title": "   "})

    assert response.status_code == 302
    assert client.get(response.headers["Location"]).status_code == 200


def test_static_assets_are_served(client):
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/editor.js").status_code == 200
    assert client.get("/static/js/maps.js").status_code == 200


def test_index_has_the_map_management_controls(client, sample_map):
    response = client.get("/")

    assert response.status_code == 200
    assert b'id="import-file"' in response.data
    assert b'id="btn-import"' in response.data
    assert b'id="import-status"' in response.data
    assert b'aria-live="polite"' in response.data
    assert b"maps.js" in response.data
    assert b"data-map-id=" in response.data
    assert b"data-map-title=" in response.data
    assert b"Rename" in response.data
    assert f'action="/maps/{sample_map.id}/delete"'.encode() in response.data


def test_deleting_a_map_removes_it_and_its_nodes(client, sample_map):
    from sqlalchemy import select

    from app import services
    from app.extensions import db
    from app.models import Node

    map_id = sample_map.id
    response = client.post(f"/maps/{map_id}/delete")

    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    with client.application.app_context():
        assert services.get_map(map_id) is None
        remaining = db.session.scalars(select(Node).where(Node.map_id == map_id)).all()
        assert remaining == []


def test_deleting_an_unknown_map_returns_404(client):
    response = client.post("/maps/4242/delete")

    assert response.status_code == 404
    assert b"Map not found" in response.data
