import pytest

from app import services
from app.models import Node


SPEC = {
    "label": "Mi vida",
    "branches": [
        {
            "label": "Inversiones",
            "side": "left",
            "yOffset": -350,
            "color": "#84CC16",
            "children": [
                {"label": "Estudio mercado casas, aptos"},
                {"label": "Libros y videos de youtube"},
            ],
        },
        {
            "label": "Profesional",
            "side": "left",
            "yOffset": -150,
            "color": "#F5C400",
            "children": [
                {"label": "Oscar Idea, Social publisher"},
                {
                    "label": "Harold idea",
                    "children": [
                        {"label": "Proyecto Pagos"},
                        {"label": "Proyecto enviar sms, email"},
                        {"label": "Proyecto bot whats"},
                    ],
                },
            ],
        },
        {
            "label": "Salud",
            "side": "right",
            "yOffset": 250,
            "color": "#2B7DE9",
            "children": [
                {"label": "Fisica", "children": [{"label": "Dientes"}]},
                {
                    "label": "Mental",
                    "children": [{"label": "Terapia, conocerme,\nNo seincible a los demas"}],
                },
            ],
        },
    ],
}


def _by_text(mind_map):
    return {node.text: node for node in mind_map.nodes}


def test_import_spec_creates_the_central_topic(db_session):
    mind_map = services.import_spec(SPEC)

    root = services.root_node(mind_map)
    assert root.text == "Mi vida"
    assert mind_map.title == "Mi vida"


def test_import_spec_keeps_the_side_and_the_offset(db_session):
    mind_map = services.import_spec(SPEC)

    nodes = _by_text(mind_map)
    assert nodes["Inversiones"].side == -1
    assert nodes["Inversiones"].y_offset == -350
    assert nodes["Salud"].side == 1
    assert nodes["Salud"].y_offset == 250


def test_import_spec_keeps_the_branch_colour(db_session):
    mind_map = services.import_spec(SPEC)

    nodes = _by_text(mind_map)
    assert nodes["Inversiones"].color == "#84CC16"
    assert nodes["Inversiones"].edge_color == "#84CC16"


def test_children_inherit_the_branch_colour(db_session):
    mind_map = services.import_spec(SPEC)

    nodes = _by_text(mind_map)
    assert nodes["Estudio mercado casas, aptos"].color == "#84CC16"
    assert nodes["Proyecto Pagos"].color == "#F5C400"


def test_nested_children_keep_their_structure(db_session):
    mind_map = services.import_spec(SPEC)

    nodes = _by_text(mind_map)
    assert nodes["Proyecto Pagos"].parent_id == nodes["Harold idea"].id
    assert nodes["Harold idea"].parent_id == nodes["Profesional"].id
    assert nodes["Profesional"].parent_id == nodes["Mi vida"].id


def test_multiline_text_is_preserved(db_session):
    mind_map = services.import_spec(SPEC)

    nodes = _by_text(mind_map)
    assert "No seincible a los demas" in nodes["Terapia, conocerme,\nNo seincible a los demas"].text


def test_import_spec_counts_every_node(db_session):
    mind_map = services.import_spec(SPEC)

    assert db_session.query(Node).count() == len(mind_map.nodes)


def test_import_spec_rejects_a_bad_branch_list(db_session):
    with pytest.raises(services.ServiceError):
        services.import_spec({"label": "x", "branches": "nope"})


def test_import_spec_rejects_a_bad_branch(db_session):
    with pytest.raises(services.ServiceError):
        services.import_spec({"label": "x", "branches": ["nope"]})


def test_import_spec_rejects_a_bad_child(db_session):
    with pytest.raises(services.ServiceError):
        services.import_spec({"label": "x", "branches": [{"label": "a", "children": ["nope"]}]})


def test_import_spec_endpoint(client):
    response = client.post("/api/maps/import-spec", json=SPEC)

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["map"]["title"] == "Mi vida"
    assert len(payload["nodes"]) == 15
    root = [n for n in payload["nodes"] if n["parent_id"] is None][0]
    assert root["text"] == "Mi vida"


def test_import_spec_endpoint_rejects_a_bad_payload(client):
    response = client.post("/api/maps/import-spec", json={"branches": "nope"})

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_the_shipped_mi_vida_spec_is_valid():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "app" / "data" / "mi-vida.json"
    spec = json.loads(path.read_text(encoding="utf-8"))

    assert spec["label"] == "Mi vida"
    assert len(spec["branches"]) == 7
    left = [b for b in spec["branches"] if b["side"] == "left"]
    right = [b for b in spec["branches"] if b["side"] == "right"]
    assert len(left) == 4
    assert len(right) == 3
