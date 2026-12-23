def test_index_lists_existing_maps(client, sample_map):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Test map" in response.data


def test_index_without_maps(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"No maps yet" in response.data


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
