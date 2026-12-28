import json

import pytest


def _root_id(client, map_id):
    payload = client.get(f"/api/maps/{map_id}").get_json()
    return [n["id"] for n in payload["nodes"] if n["parent_id"] is None][0]


# --------------------------------------------------------------------------- #
# Maps
# --------------------------------------------------------------------------- #
def test_list_maps_is_empty_at_first(client):
    response = client.get("/api/maps")

    assert response.status_code == 200
    assert response.get_json() == {"maps": []}


def test_create_map(client):
    response = client.post("/api/maps", json={"title": "API map"})

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["title"] == "API map"
    assert payload["node_count"] == 1


def test_get_map(client, sample_map):
    response = client.get(f"/api/maps/{sample_map.id}")

    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload["nodes"]) == 3
    assert len(payload["positions"]) == 3
    assert payload["map"]["title"] == "Test map"


def test_get_unknown_map_returns_404(client):
    response = client.get("/api/maps/4242")

    assert response.status_code == 404
    assert "error" in response.get_json()


def test_update_map(client, sample_map):
    response = client.patch(f"/api/maps/{sample_map.id}", json={"title": "Patched"})

    assert response.status_code == 200
    assert response.get_json()["title"] == "Patched"


def test_update_map_rejects_an_invalid_viewport(client, sample_map):
    response = client.patch(
        f"/api/maps/{sample_map.id}", json={"viewport_zoom": "not-a-number"}
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_update_unknown_map_returns_404(client):
    assert client.patch("/api/maps/4242", json={"title": "x"}).status_code == 404


def test_delete_map(client, sample_map):
    assert client.delete(f"/api/maps/{sample_map.id}").status_code == 200
    assert client.get(f"/api/maps/{sample_map.id}").status_code == 404


def test_delete_unknown_map_returns_404(client):
    assert client.delete("/api/maps/4242").status_code == 404


def test_duplicate_map_returns_the_new_map(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/duplicate")

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["map"]["id"] != sample_map.id
    assert payload["map"]["title"] == "Test map (copy)"
    assert len(payload["nodes"]) == 3


def test_duplicate_unknown_map_returns_404(client):
    response = client.post("/api/maps/4242/duplicate")

    assert response.status_code == 404
    assert "error" in response.get_json()


def test_relayout(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/relayout")

    assert response.status_code == 200
    assert len(response.get_json()["positions"]) == 3


def test_relayout_unknown_map_returns_404(client):
    assert client.post("/api/maps/4242/relayout").status_code == 404


def test_arrange_releases_pinned_nodes(client, sample_map):
    root_id = _root_id(client, sample_map.id)
    client.patch(
        f"/api/nodes/{root_id}", json={"pos_x": 120.0, "pos_y": 30.0, "pinned": True}
    )

    response = client.post(f"/api/maps/{sample_map.id}/arrange")

    assert response.status_code == 200
    payload = response.get_json()
    root = [n for n in payload["nodes"] if n["id"] == root_id][0]
    assert root["pinned"] is False
    assert payload["positions"][str(root_id)]["x"] == 0.0


def test_arrange_on_an_unknown_map_returns_404(client):
    assert client.post("/api/maps/4242/arrange").status_code == 404


def test_flip_promotes_a_second_level_node(client, sample_map):
    nodes = client.get(f"/api/maps/{sample_map.id}").get_json()["nodes"]
    root_id = [n["id"] for n in nodes if n["parent_id"] is None][0]
    child_id = [n["id"] for n in nodes if n["parent_id"] == root_id][0]

    response = client.post(f"/api/nodes/{child_id}/flip")

    assert response.status_code == 200
    payload = response.get_json()
    flipped = [n for n in payload["nodes"] if n["id"] == child_id][0]
    old_root = [n for n in payload["nodes"] if n["id"] == root_id][0]
    assert flipped["parent_id"] is None
    assert old_root["parent_id"] == child_id


def test_flip_of_a_deep_node_returns_400(client, sample_map):
    nodes = client.get(f"/api/maps/{sample_map.id}").get_json()["nodes"]
    root_id = [n["id"] for n in nodes if n["parent_id"] is None][0]
    child_id = [n["id"] for n in nodes if n["parent_id"] == root_id][0]
    grandchild_id = [n["id"] for n in nodes if n["parent_id"] == child_id][0]

    response = client.post(f"/api/nodes/{grandchild_id}/flip")

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_flip_of_an_unknown_node_returns_404(client):
    assert client.post("/api/nodes/4242/flip").status_code == 404


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def test_create_node(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.post(
        f"/api/maps/{sample_map.id}/nodes",
        json={"parent_id": root_id, "text": "From API", "edge_color": "#FF00FF"},
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["node"]["text"] == "From API"
    assert payload["node"]["edge_color"] == "#FF00FF"
    assert payload["node"]["parent_id"] == root_id
    # The whole map travels back so the client needs no second round trip.
    assert len(payload["nodes"]) == 4
    assert len(payload["positions"]) == 4


def test_created_node_gets_an_automatic_line_colour(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    payload = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": root_id, "text": "Auto"}
    ).get_json()

    node = payload["node"]
    # The colour is never picked by hand: the central topic of a plain map
    # still carries the default white, so the child gets an automatic hue.
    assert node["color"] != "#FFFFFF"
    assert node["edge_color"] == node["color"]


def test_created_node_inherits_the_colour_of_its_branch(client, sample_map):
    root_id = _root_id(client, sample_map.id)
    client.patch(f"/api/nodes/{root_id}", json={"color": "#E53935", "edge_color": "#E53935"})

    payload = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": root_id, "text": "Dormir"}
    ).get_json()

    assert payload["node"]["color"] == "#E53935"
    assert payload["node"]["edge_color"] == "#E53935"


def test_create_node_without_parent_uses_the_root(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/nodes", json={"text": "Auto"})

    assert response.status_code == 201
    assert response.get_json()["node"]["parent_id"] == _root_id(client, sample_map.id)


def test_create_node_with_an_unknown_parent_returns_400(client, sample_map):
    response = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": 999999}
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_create_node_on_an_unknown_map_returns_404(client):
    assert client.post("/api/maps/4242/nodes", json={}).status_code == 404


def test_update_node(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.patch(
        f"/api/nodes/{root_id}", json={"text": "Renamed", "color": "#00FF00"}
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["node"]["text"] == "Renamed"
    assert payload["node"]["color"] == "#00FF00"
    # Changing the fill keeps the connector colour in sync.
    assert payload["node"]["edge_color"] != "#00FF00"
    assert len(payload["nodes"]) == 3


def test_create_node_accepts_a_type(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.post(
        f"/api/maps/{sample_map.id}/nodes",
        json={"parent_id": root_id, "text": "Task node", "type": "task"},
    )

    assert response.status_code == 201
    assert response.get_json()["node"]["type"] == "task"


def test_update_node_round_trips_the_metadata(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.patch(
        f"/api/nodes/{root_id}",
        json={
            "type": "task",
            "checked": True,
            "due_date": "2026-12-31",
            "metric": "5 km",
            "frequency": "daily",
            "note": "Every morning",
            "url": "https://example.test/run",
            "attachment": "plan.pdf",
            "image": "runner.png",
            "font_size": 18.0,
            "font_weight": 700,
            "relation_to": 7,
            "relation_label": "depends on",
        },
    )

    assert response.status_code == 200
    node = response.get_json()["node"]
    assert node["type"] == "task"
    assert node["checked"] is True
    assert node["due_date"] == "2026-12-31"
    assert node["metric"] == "5 km"
    assert node["frequency"] == "daily"
    assert node["note"] == "Every morning"
    assert node["url"] == "https://example.test/run"
    assert node["attachment"] == "plan.pdf"
    assert node["image"] == "runner.png"
    assert node["font_size"] == 18.0
    assert node["font_weight"] == 700
    assert node["relation_to"] == 7
    assert node["relation_label"] == "depends on"


def test_update_node_clears_the_metadata(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.patch(
        f"/api/nodes/{root_id}",
        json={"note": "temporary", "url": "https://example.test", "relation_to": 3},
    )
    assert response.status_code == 200

    response = client.patch(
        f"/api/nodes/{root_id}", json={"note": "", "url": "", "relation_to": None}
    )

    assert response.status_code == 200
    node = response.get_json()["node"]
    assert node["note"] == ""
    assert node["url"] == ""
    assert node["relation_to"] is None


def test_update_positions_in_bulk(client, sample_map):
    nodes = client.get(f"/api/maps/{sample_map.id}").get_json()["nodes"]
    root = [n for n in nodes if n["parent_id"] is None][0]

    response = client.patch(
        f"/api/maps/{sample_map.id}/nodes/positions",
        json={"items": [{"id": root["id"], "pos_x": 40.0, "pos_y": -15.0}]},
    )

    assert response.status_code == 200
    updated = [n for n in response.get_json()["nodes"] if n["id"] == root["id"]][0]
    assert updated["pos_x"] == 40.0
    assert updated["pos_y"] == -15.0


def test_update_positions_ignores_unknown_nodes(client, sample_map):
    response = client.patch(
        f"/api/maps/{sample_map.id}/nodes/positions",
        json={"items": [{"id": 999999, "pos_x": 1, "pos_y": 1}, "junk"]},
    )

    assert response.status_code == 200
    assert len(response.get_json()["nodes"]) == 3


def test_update_positions_on_an_unknown_map_returns_404(client):
    assert client.patch("/api/maps/4242/nodes/positions", json={"items": []}).status_code == 404


def test_update_node_rejects_an_invalid_payload(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.patch(f"/api/nodes/{root_id}", json={"pos_x": "abc"})

    assert response.status_code == 400


def test_update_node_rejects_a_cycle(client, sample_map):
    root_id = _root_id(client, sample_map.id)
    payload = client.get(f"/api/maps/{sample_map.id}").get_json()
    child_id = [n["id"] for n in payload["nodes"] if n["parent_id"] == root_id][0]

    response = client.patch(f"/api/nodes/{root_id}", json={"parent_id": child_id})

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_update_unknown_node_returns_404(client):
    assert client.patch("/api/nodes/4242", json={"text": "x"}).status_code == 404


def test_delete_node_removes_the_subtree(client, sample_map):
    root_id = _root_id(client, sample_map.id)

    response = client.delete(f"/api/nodes/{root_id}")

    assert response.status_code == 200
    assert response.get_json()["removed"] == 3
    assert len(client.get(f"/api/maps/{sample_map.id}").get_json()["nodes"]) == 0


def test_delete_unknown_node_returns_404(client):
    assert client.delete("/api/nodes/4242").status_code == 404


# --------------------------------------------------------------------------- #
# The AI seam
# --------------------------------------------------------------------------- #
def test_ai_suggest_reports_that_no_provider_is_configured(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/ai/suggest", json={})

    assert response.status_code == 501
    payload = response.get_json()
    assert payload["error"] == "ai_not_configured"
    assert payload["message"] == "No AI provider is configured for this instance."


def test_ai_suggest_calls_the_provider_when_there_is_one(client, sample_map, monkeypatch):
    from app import api

    class FakeProvider:
        def suggest(self, map_id, payload):
            return {"suggestion": "Take a walk", "map_id": map_id, "prompt": payload}

    monkeypatch.setattr(api, "ai_provider", lambda: FakeProvider())

    response = client.post(
        f"/api/maps/{sample_map.id}/ai/suggest", json={"prompt": "ideas"}
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["suggestion"] == "Take a walk"
    assert payload["map_id"] == sample_map.id
    assert payload["prompt"] == {"prompt": "ideas"}


# --------------------------------------------------------------------------- #
# Import, export and tree replacement
# --------------------------------------------------------------------------- #
def test_export_json(client, sample_map):
    response = client.get(f"/api/maps/{sample_map.id}/export.json")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["title"] == "Test map"
    assert payload["root"]["text"] == "Central idea"


def test_export_json_of_an_unknown_map_returns_404(client):
    assert client.get("/api/maps/4242/export.json").status_code == 404


def test_export_opml(client, sample_map):
    response = client.get(f"/api/maps/{sample_map.id}/export.opml")

    assert response.status_code == 200
    assert "text/xml" in response.headers["Content-Type"]
    assert "<opml" in response.data.decode()


def test_export_opml_of_an_unknown_map_returns_404(client):
    assert client.get("/api/maps/4242/export.opml").status_code == 404


def test_import_json(client):
    response = client.post(
        "/api/maps/import",
        json={"title": "Imported", "root": {"text": "Root", "children": [{"text": "Leaf"}]}},
    )

    assert response.status_code == 201
    assert len(response.get_json()["nodes"]) == 2


def test_import_opml(client):
    xml = (
        "<opml version='2.0'><head><title>OPML map</title></head>"
        "<body><outline text='Root'><outline text='Child'/></outline></body></opml>"
    )

    response = client.post("/api/maps/import", json={"opml": xml})

    assert response.status_code == 201
    assert response.get_json()["map"]["title"] == "OPML map"


def test_import_invalid_opml_returns_400(client):
    response = client.post("/api/maps/import", json={"opml": "<not-opml"})

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_replace_tree(client, sample_map):
    response = client.put(
        f"/api/maps/{sample_map.id}/tree",
        json={"title": "Rebuilt", "root": {"text": "New root", "children": [{"text": "Leaf"}]}},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["map"]["title"] == "Rebuilt"
    assert len(payload["nodes"]) == 2


def test_replace_tree_rejects_an_invalid_root(client, sample_map):
    response = client.put(
        f"/api/maps/{sample_map.id}/tree", json={"root": "not-an-object"}
    )

    assert response.status_code == 400


def test_replace_tree_of_an_unknown_map_returns_404(client):
    assert client.put("/api/maps/4242/tree", json={"root": None}).status_code == 404


def test_replacing_the_tree_keeps_the_task_metadata(client, sample_map):
    root_id = _root_id(client, sample_map.id)
    tree = {
        "text": "Central idea",
        "type": "task",
        "due_date": "2026-03-01",
        "metric": "3 veces por semana",
        "frequency": "daily",
        "checked": True,
        "note": "revisar",
        "selected": True,
        "children": [],
    }

    response = client.put(
        f"/api/maps/{sample_map.id}/tree", json={"title": "Tree", "root": tree}
    )

    assert response.status_code == 200
    node = response.get_json()["nodes"][0]
    assert node["type"] == "task"
    assert node["due_date"] == "2026-03-01"
    assert node["metric"] == "3 veces por semana"
    assert node["frequency"] == "daily"
    assert node["checked"] is True
    assert node["note"] == "revisar"
    assert node["selected"] is True


# --------------------------------------------------------------------------- #
# The export carries the placement, and the import gives it back
# --------------------------------------------------------------------------- #
PLACEMENT = {"pos_x": -260.0, "pos_y": 48.0, "pinned": True, "side": -1, "y_offset": -33.5}


def _placed_child(client, map_id):
    """Add a child with a full placement detail and return its id."""
    root_id = _root_id(client, map_id)
    child_id = client.post(
        f"/api/maps/{map_id}/nodes",
        json={"parent_id": root_id, "text": "Placed child"},
    ).get_json()["node"]["id"]
    client.patch(f"/api/nodes/{child_id}", json=PLACEMENT)
    return child_id


def _child_named(nodes, text):
    return [node for node in nodes if node["text"] == text][0]


def test_the_json_export_carries_the_placement_of_every_node(client, sample_map):
    _placed_child(client, sample_map.id)

    payload = client.get(f"/api/maps/{sample_map.id}/export.json").get_json()

    child = _child_named(payload["root"]["children"], "Placed child")
    assert child["pos_x"] == -260.0
    assert child["pos_y"] == 48.0
    assert child["pinned"] is True
    assert child["side"] == -1
    assert child["y_offset"] == -33.5


def test_the_json_round_trip_keeps_the_placement_of_every_node(client, sample_map):
    _placed_child(client, sample_map.id)
    exported = client.get(f"/api/maps/{sample_map.id}/export.json").get_json()

    response = client.post("/api/maps/import", json=exported)

    assert response.status_code == 201
    nodes = response.get_json()["nodes"]
    child = _child_named(nodes, "Placed child")
    assert (child["pos_x"], child["pos_y"]) == (-260.0, 48.0)
    assert child["pinned"] is True
    assert child["side"] == -1
    assert child["y_offset"] == -33.5


def test_the_opml_export_carries_the_placement_of_every_node(client, sample_map):
    _placed_child(client, sample_map.id)

    xml = client.get(f"/api/maps/{sample_map.id}/export.opml").data.decode()

    assert "_posX=" in xml
    assert "_posY=" in xml
    assert "_pinned=" in xml
    assert "_side=" in xml
    assert "_yOffset=" in xml
    assert '_side="-1"' in xml
    assert '_yOffset="-33.5"' in xml


def test_the_opml_round_trip_keeps_the_placement_of_every_node(client, sample_map):
    _placed_child(client, sample_map.id)
    xml = client.get(f"/api/maps/{sample_map.id}/export.opml").data.decode()

    response = client.post("/api/maps/import", json={"opml": xml})

    assert response.status_code == 201
    nodes = response.get_json()["nodes"]
    child = _child_named(nodes, "Placed child")
    assert (child["pos_x"], child["pos_y"]) == (-260.0, 48.0)
    assert child["pinned"] is True
    assert child["side"] == -1
    assert child["y_offset"] == -33.5


# --------------------------------------------------------------------------- #
# A new node only touches itself
# --------------------------------------------------------------------------- #
def test_adding_a_node_leaves_the_other_nodes_where_they_were(client, sample_map):
    before = client.get(f"/api/maps/{sample_map.id}").get_json()
    root_id = _root_id(client, sample_map.id)
    stored_before = {node["id"]: node for node in before["nodes"]}

    response = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": root_id, "text": "New"}
    )

    assert response.status_code == 201
    payload = response.get_json()
    new_id = payload["node"]["id"]
    for node in payload["nodes"]:
        if node["id"] == new_id:
            continue
        assert node["pos_x"] == stored_before[node["id"]]["pos_x"]
        assert node["pos_y"] == stored_before[node["id"]]["pos_y"]
        assert node["pinned"] == stored_before[node["id"]]["pinned"]


def test_adding_a_node_does_not_change_the_positions_of_the_other_nodes(
    client, sample_map
):
    before = client.get(f"/api/maps/{sample_map.id}").get_json()
    root_id = _root_id(client, sample_map.id)

    payload = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": root_id, "text": "New"}
    ).get_json()

    new_id = str(payload["node"]["id"])
    after = {
        key: value for key, value in payload["positions"].items() if key != new_id
    }
    assert after == before["positions"]


def test_a_new_node_lands_next_to_its_parent_on_the_side_of_its_branch(
    client, sample_map
):
    nodes = client.get(f"/api/maps/{sample_map.id}").get_json()["nodes"]
    root_id = [n["id"] for n in nodes if n["parent_id"] is None][0]
    child_id = [n["id"] for n in nodes if n["parent_id"] == root_id][0]
    # The branch is dragged to the left of the central topic.
    client.patch(f"/api/nodes/{child_id}", json={"pos_x": -300.0, "pos_y": 0.0})

    payload = client.post(
        f"/api/maps/{sample_map.id}/nodes", json={"parent_id": child_id, "text": "Left"}
    ).get_json()

    node = payload["node"]
    assert node["pos_x"] == pytest.approx(-600.0)
    # The branch already has a child, so the new one lands under it.
    assert node["pos_y"] == pytest.approx(88.0)
    assert node["pinned"] is True
