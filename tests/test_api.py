import json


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


def test_relayout(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/relayout")

    assert response.status_code == 200
    assert len(response.get_json()["positions"]) == 3


def test_relayout_unknown_map_returns_404(client):
    assert client.post("/api/maps/4242/relayout").status_code == 404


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
    assert payload["text"] == "From API"
    assert payload["edge_color"] == "#FF00FF"
    assert payload["parent_id"] == root_id


def test_create_node_without_parent_uses_the_root(client, sample_map):
    response = client.post(f"/api/maps/{sample_map.id}/nodes", json={"text": "Auto"})

    assert response.status_code == 201
    assert response.get_json()["parent_id"] == _root_id(client, sample_map.id)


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
    assert payload["text"] == "Renamed"
    assert payload["color"] == "#00FF00"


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
