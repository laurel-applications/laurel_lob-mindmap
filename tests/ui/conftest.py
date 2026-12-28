"""Fixtures for the UI tests.

The editor is a browser application, so the UI tests drive a real Chromium
against a real server. The server runs in a thread of the same process, so the
requests also count towards the coverage of ``app/``.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

from werkzeug.serving import make_server  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402


def api(base_url: str, method: str, path: str, payload=None):
    """Small JSON client so the tests do not need an extra dependency."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            body = response.read().decode()
            return response.status, json.loads(body) if body else None
    except urllib.error.HTTPError as error:
        return error.code, None


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    # A file based database: an in-memory one shares a single connection
    # between the server threads, which SQLite does not allow.
    db_path = tmp_path_factory.mktemp("ui") / "mindmap.db"
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///%s" % db_path,
        }
    )
    with app.app_context():
        db.create_all()

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d" % server.server_port
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.fixture(scope="session")
def browser():
    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.fixture()
def page(browser):
    context = browser.new_context(viewport={"width": 1500, "height": 950})
    page = context.new_page()
    page.set_default_timeout(8000)
    yield page
    context.close()


@pytest.fixture()
def simple_map(live_server):
    """A map with a central topic, two branches and one leaf."""
    status, payload = api(
        live_server,
        "POST",
        "/api/maps",
        {"title": "UI map"},
    )
    assert status == 201
    map_id = payload["id"]

    status, payload = api(live_server, "GET", "/api/maps/%d" % map_id)
    root_id = [n["id"] for n in payload["nodes"] if n["parent_id"] is None][0]

    branches = {}
    for label in ("Branch A", "Branch B"):
        status, payload = api(
            live_server,
            "POST",
            "/api/maps/%d/nodes" % map_id,
            {"parent_id": root_id, "text": label},
        )
        assert status == 201
        branches[label] = payload["node"]["id"]
        if label == "Branch A":
            api(
                live_server,
                "POST",
                "/api/maps/%d/nodes" % map_id,
                {"parent_id": payload["node"]["id"], "text": "Leaf"},
            )
    # A new child of the central topic always lands on its right, so the
    # second branch is moved to the left: the map has a branch on each side,
    # the way a user arranges it.
    status, _ = api(
        live_server,
        "PATCH",
        "/api/nodes/%d" % branches["Branch B"],
        {"pos_x": -300.0, "pos_y": 0.0},
    )
    assert status == 200
    return map_id


@pytest.fixture()
def editor(page, live_server, simple_map):
    """Open the editor of the simple map and wait for it to render."""
    page.goto("%s/maps/%d" % (live_server, simple_map))
    page.wait_for_selector("#layer-nodes > g.node")
    page.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    return page


def node_boxes(page):
    """Bounding box of every rendered label, in page coordinates."""
    return page.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-nodes > g.node text')).map((t) => {
             const r = t.getBoundingClientRect();
             return { text: t.textContent, x: r.x, y: r.y, w: r.width, h: r.height };
           })"""
    )


def overlaps(boxes):
    """Pairs of labels that overlap."""
    found = []
    for index, first in enumerate(boxes):
        for second in boxes[index + 1:]:
            if first["w"] == 0 or second["w"] == 0:
                continue
            hit = (
                first["x"] < second["x"] + second["w"]
                and second["x"] < first["x"] + first["w"]
                and first["y"] < second["y"] + second["h"]
                and second["y"] < first["y"] + first["h"]
            )
            if hit:
                found.append((first["text"], second["text"]))
    return found
