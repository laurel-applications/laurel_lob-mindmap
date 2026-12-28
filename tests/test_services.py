import xml.etree.ElementTree as ET
from datetime import datetime

import pytest

from app import services
from app.colors import derive_edge_color
from app.extensions import db
from app.models import MindMap, Node
from app.services import DEFAULT_EDGE_COLOR, DEFAULT_NODE_COLOR


def _root(mind_map):
    return services.root_node(mind_map)


def _children(mind_map, parent):
    return [n for n in mind_map.nodes if n.parent_id == parent.id]


# --------------------------------------------------------------------------- #
# Maps
# --------------------------------------------------------------------------- #
def test_create_map_creates_a_root_node(db_session):
    mind_map = services.create_map("My map")

    assert mind_map.id is not None
    assert mind_map.title == "My map"
    root = _root(mind_map)
    assert root is not None
    assert root.text == "Central idea"


def test_create_map_falls_back_to_default_title(db_session):
    assert services.create_map("   ").title == "Untitled map"


def test_list_maps_returns_every_map(db_session):
    first = services.create_map("First")
    second = services.create_map("Second")

    ids = [m.id for m in services.list_maps()]

    assert first.id in ids
    assert second.id in ids


def test_get_map_and_get_node(db_session, sample_map):
    assert services.get_map(sample_map.id).id == sample_map.id
    assert services.get_map(999999) is None
    assert services.get_node(_root(sample_map).id) is not None
    assert services.get_node(999999) is None


def test_update_map_changes_title_and_viewport(db_session, sample_map):
    services.update_map(
        sample_map, {"title": "Renamed", "viewport_zoom": 1.5, "viewport_x": 10}
    )

    assert sample_map.title == "Renamed"
    assert sample_map.viewport_zoom == 1.5
    assert sample_map.viewport_x == 10.0


def test_update_map_keeps_the_title_when_blank(db_session, sample_map):
    services.update_map(sample_map, {"title": "   "})

    assert sample_map.title == "Test map"


def test_delete_map_removes_its_nodes(db_session, sample_map):
    services.delete_map(sample_map)

    assert services.get_map(sample_map.id) is None
    assert db.session.query(Node).count() == 0


# --------------------------------------------------------------------------- #
# Duplicate
# --------------------------------------------------------------------------- #
def _detailed_map(db_session):
    """A map with a placed node, task metadata and a dated comment."""
    mind_map = services.create_map("Original map")
    root = services.root_node(mind_map)
    services.update_node(
        root,
        {
            "text": "Root idea",
            "color": "#123456",
            "pos_x": 42.0,
            "pos_y": -7.0,
            "pinned": True,
            "side": -1,
            "y_offset": 3.5,
        },
    )
    services.create_node(
        mind_map,
        {
            "parent_id": root.id,
            "text": "A task",
            "type": "task",
            "due_date": "2026-12-31",
            "metric": "5/day",
            "note": "Do it",
        },
    )
    comment = services.add_comment(mind_map, {"description": "Remember the milk"})
    comment.created_at = datetime(2026, 1, 2, 3, 4, 5)
    db.session.commit()
    db_session.expire_all()
    return mind_map


def _node_facts(nodes):
    """Every detail of a node that has to survive a duplication."""
    return sorted(
        (
            node.text,
            node.color,
            node.text_color,
            node.edge_color,
            node.type,
            node.due_date,
            node.metric,
            node.frequency,
            node.note,
            node.checked,
            node.collapsed,
            round(node.pos_x, 4),
            round(node.pos_y, 4),
            bool(node.pinned),
            int(node.side),
            round(node.y_offset, 4),
        )
        for node in nodes
    )


def test_duplicate_map_copies_every_node_with_its_detail(db_session):
    source = _detailed_map(db_session)

    copy = services.duplicate_map(source)

    assert copy.id is not None
    assert copy.id != source.id
    assert len(copy.nodes) == len(source.nodes)
    assert _node_facts(copy.nodes) == _node_facts(source.nodes)


def test_duplicate_map_copies_the_comments_with_their_timestamps(db_session):
    source = _detailed_map(db_session)
    original = services.list_comments(source)
    assert len(original) == 1
    original_at = original[0].created_at

    copy = services.duplicate_map(source)

    copied = services.list_comments(copy)
    assert len(copied) == 1
    assert copied[0].description == "Remember the milk"
    assert copied[0].created_at == original_at


def test_duplicate_map_leaves_the_original_untouched(db_session):
    source = _detailed_map(db_session)
    nodes_before = _node_facts(source.nodes)
    comments_before = [
        (c.description, c.created_at) for c in services.list_comments(source)
    ]

    copy = services.duplicate_map(source)
    db_session.expire_all()

    assert source.title == "Original map"
    assert _node_facts(source.nodes) == nodes_before
    assert [
        (c.description, c.created_at) for c in services.list_comments(source)
    ] == comments_before
    assert copy.id != source.id
    assert len(copy.nodes) == len(source.nodes)


def test_duplicate_map_titles_the_copy(db_session):
    source = services.create_map("Original map")

    copy = services.duplicate_map(source)

    assert copy.title == "Original map (copy)"
    assert source.title == "Original map"


def test_the_second_copy_of_a_map_is_numbered(db_session):
    source = services.create_map("Original map")

    first = services.duplicate_map(source)
    second = services.duplicate_map(source)

    assert first.title == "Original map (copy)"
    assert second.title == "Original map (copy 2)"


def test_duplicate_map_keeps_the_placement_pinned(db_session):
    source = _detailed_map(db_session)
    root = services.root_node(source)
    services.update_node(root, {"pos_x": 120.0, "pos_y": 40.0, "pinned": True})

    copy = services.duplicate_map(source)

    copied_root = services.root_node(copy)
    assert copied_root.pos_x == 120.0
    assert copied_root.pos_y == 40.0
    assert copied_root.pinned is True


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def test_create_node_attaches_to_the_root_by_default(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Default child"})

    assert node.parent_id == _root(sample_map).id
    # The sample map already has one child, so the new node goes after it.
    assert node.sort_order == 1


def test_create_node_uses_the_payload_colors(db_session, sample_map):
    node = services.create_node(
        sample_map,
        {
            "text": "Colored",
            "color": "#FF0000",
            "text_color": "#000000",
            "edge_color": "#00FF00",
            "pos_x": 3.0,
            "pos_y": 4.0,
        },
    )

    assert node.color == "#FF0000"
    assert node.text_color == "#000000"
    assert node.edge_color == "#00FF00"
    assert node.pos_x == 3.0
    assert node.pos_y == 4.0


def test_create_node_rejects_an_unknown_parent(db_session, sample_map):
    with pytest.raises(services.ServiceError):
        services.create_node(sample_map, {"parent_id": 999999})


def test_create_node_assigns_colours_automatically(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Automatic"})

    # The colour is never picked by hand. The central topic of a plain map
    # still carries the default white, which is not a branch colour, so the
    # child gets an automatic hue of its own instead of inheriting white.
    assert node.color != DEFAULT_NODE_COLOR
    assert node.edge_color == node.color


def test_create_node_without_a_parent_gets_an_automatic_colour(db_session, sample_map):
    services.delete_node(_root(sample_map))

    node = services.create_node(sample_map, {"text": "New root"})

    assert node.color != DEFAULT_NODE_COLOR
    assert node.edge_color != DEFAULT_EDGE_COLOR
    assert node.edge_color == node.color


def test_create_node_inherits_the_colour_of_its_branch(db_session, sample_map):
    root = _root(sample_map)
    services.update_node(root, {"color": "#E53935", "edge_color": "#E53935"})

    node = services.create_node(sample_map, {"parent_id": root.id, "text": "Dormir 8 horas"})

    assert node.color == "#E53935"
    assert node.edge_color == "#E53935"


def test_create_node_keeps_an_explicit_colour(db_session, sample_map):
    root = _root(sample_map)
    services.update_node(root, {"color": "#E53935", "edge_color": "#E53935"})

    node = services.create_node(
        sample_map, {"parent_id": root.id, "text": "Explicit", "color": "#84CC16"}
    )

    assert node.color == "#84CC16"
    assert node.edge_color != "#84CC16"


def test_create_node_stores_the_metadata(db_session, sample_map):
    node = services.create_node(
        sample_map,
        {
            "text": "Correr",
            "type": "task",
            "checked": True,
            "due_date": "2026-12-31",
            "metric": "5 km",
            "frequency": "daily",
            "note": "Cada mañana",
            "url": "https://example.test/run",
            "attachment": "plan.pdf",
            "image": "runner.png",
            "font_size": 18.0,
            "font_weight": 700,
            "relation_to": 7,
            "relation_label": "depends on",
        },
    )

    assert node.type == "task"
    assert node.checked is True
    assert node.due_date == "2026-12-31"
    assert node.metric == "5 km"
    assert node.frequency == "daily"
    assert node.note == "Cada mañana"
    assert node.url == "https://example.test/run"
    assert node.attachment == "plan.pdf"
    assert node.image == "runner.png"
    assert node.font_size == 18.0
    assert node.font_weight == 700
    assert node.relation_to == 7
    assert node.relation_label == "depends on"


def test_create_node_defaults_the_metadata(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Plain"})

    assert node.type == "node"
    assert node.checked is False
    assert node.due_date == ""
    assert node.frequency == ""
    assert node.relation_to is None


def test_create_node_derives_the_line_colour_from_an_explicit_fill(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Explicit", "color": "#FFE082"})

    assert node.color == "#FFE082"
    assert node.edge_color != "#FFE082"
    assert node.edge_color != DEFAULT_EDGE_COLOR


def test_update_node_keeps_the_line_colour_in_sync_with_the_fill(db_session, sample_map):
    node = _root(sample_map)

    services.update_node(node, {"color": "#FFE082"})

    assert node.edge_color == derive_edge_color("#FFE082")


def test_update_node_keeps_an_explicit_line_colour(db_session, sample_map):
    node = _root(sample_map)

    services.update_node(node, {"color": "#FFE082", "edge_color": "#123456"})

    assert node.edge_color == "#123456"


def test_update_positions_applies_a_batch(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]

    updated = services.update_positions(
        sample_map,
        [{"id": root.id, "pos_x": 12.0, "pos_y": -4.0}, {"id": child.id, "pos_x": 1.0}],
    )

    assert len(updated) == 2
    assert root.pos_x == 12.0
    assert root.pos_y == -4.0
    assert child.pos_x == 1.0


def test_update_positions_skips_unknown_and_malformed_items(db_session, sample_map):
    updated = services.update_positions(
        sample_map, [{"id": 999999, "pos_x": 1.0}, "junk", {"no": "id"}]
    )

    assert updated == []


def test_update_node_can_pin_a_node(db_session, sample_map):
    root = _root(sample_map)

    services.update_node(root, {"pos_x": 120.0, "pos_y": 30.0, "pinned": True})

    assert root.pinned is True
    assert root.pos_x == 120.0
    assert root.pos_y == 30.0


def test_update_positions_can_pin_a_node(db_session, sample_map):
    root = _root(sample_map)

    services.update_positions(
        sample_map, [{"id": root.id, "pos_x": 5.0, "pos_y": 6.0, "pinned": True}]
    )

    assert root.pinned is True


def test_auto_arrange_releases_every_pinned_node(db_session, sample_map):
    root = _root(sample_map)
    services.update_node(root, {"pos_x": 120.0, "pos_y": 30.0, "pinned": True})

    services.auto_arrange(sample_map)

    assert root.pinned is False
    assert root.pos_x == 0.0
    assert root.pos_y == 0.0
    positions = services.layout_for_map(sample_map)
    assert positions[root.id][0] == pytest.approx(0.0)


# --------------------------------------------------------------------------- #
# Flipping a second level node into the new root
# --------------------------------------------------------------------------- #
def test_flip_promotes_a_second_level_node_to_root(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]
    sibling = services.create_node(sample_map, {"parent_id": root.id, "text": "Sibling"})

    services.flip_node(child)

    assert child.parent_id is None
    assert root.parent_id == child.id
    # The other branch stays with the old root.
    assert sibling.parent_id == root.id


def test_flip_keeps_the_subtrees(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]
    grandchild = _children(sample_map, child)[0]

    services.flip_node(child)

    assert grandchild.parent_id == child.id
    assert root.children == [] or all(c.parent_id == root.id for c in root.children)


def test_flip_rejects_the_root(db_session, sample_map):
    with pytest.raises(services.ServiceError):
        services.flip_node(_root(sample_map))


def test_flip_rejects_nodes_below_the_second_level(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]
    grandchild = _children(sample_map, child)[0]

    with pytest.raises(services.ServiceError):
        services.flip_node(grandchild)


def test_create_node_rejects_a_parent_from_another_map(db_session, sample_map):
    other = services.create_map("Other")
    other_root = _root(other).id

    with pytest.raises(services.ServiceError):
        services.create_node(sample_map, {"parent_id": other_root})


def test_create_node_without_parent_creates_a_new_root(db_session, sample_map):
    services.delete_node(_root(sample_map))

    node = services.create_node(sample_map, {"text": "New root"})

    assert node.parent_id is None


def test_descendant_ids_collects_the_subtree(db_session, sample_map):
    assert len(services.descendant_ids(_root(sample_map))) == 2


def test_node_depths_counts_levels(db_session, sample_map):
    depths = services.node_depths(sample_map)

    assert sorted(depths.values()) == [0, 1, 2]


def test_update_node_changes_every_field(db_session, sample_map):
    node = _root(sample_map)
    services.update_node(
        node,
        {
            "text": "Renamed",
            "color": "#123456",
            "text_color": "#654321",
            "edge_color": "#ABCDEF",
            "collapsed": True,
            "pos_x": 5.0,
            "pos_y": -3.0,
            "sort_order": 7,
        },
    )

    assert node.text == "Renamed"
    assert node.color == "#123456"
    assert node.text_color == "#654321"
    assert node.edge_color == "#ABCDEF"
    assert node.collapsed is True
    assert node.pos_x == 5.0
    assert node.pos_y == -3.0
    assert node.sort_order == 7


def test_update_node_keeps_the_text_when_blank(db_session, sample_map):
    node = _root(sample_map)
    services.update_node(node, {"text": "   "})

    assert node.text == "Central idea"


def test_update_node_stores_and_clears_the_metadata(db_session, sample_map):
    node = _root(sample_map)

    services.update_node(
        node,
        {
            "type": "task",
            "checked": True,
            "due_date": "2026-12-31",
            "metric": "5 km",
            "frequency": "weekly",
            "note": "A note",
            "url": "https://example.test",
            "attachment": "plan.pdf",
            "image": "photo.png",
            "font_size": 20.0,
            "font_weight": 700,
            "relation_to": 9,
            "relation_label": "blocks",
        },
    )

    assert node.type == "task"
    assert node.checked is True
    assert node.due_date == "2026-12-31"
    assert node.metric == "5 km"
    assert node.frequency == "weekly"
    assert node.note == "A note"
    assert node.url == "https://example.test"
    assert node.attachment == "plan.pdf"
    assert node.image == "photo.png"
    assert node.font_size == 20.0
    assert node.font_weight == 700
    assert node.relation_to == 9
    assert node.relation_label == "blocks"

    # An empty value clears the field instead of being ignored.
    services.update_node(
        node,
        {
            "type": "",
            "checked": False,
            "due_date": "",
            "metric": "",
            "frequency": "",
            "note": "",
            "url": "",
            "attachment": "",
            "image": "",
            "font_size": 0.0,
            "font_weight": 0,
            "relation_to": None,
            "relation_label": "",
        },
    )

    assert node.type == ""
    assert node.checked is False
    assert node.due_date == ""
    assert node.metric == ""
    assert node.frequency == ""
    assert node.note == ""
    assert node.url == ""
    assert node.attachment == ""
    assert node.image == ""
    assert node.font_size == 0.0
    assert node.font_weight == 0
    assert node.relation_to is None
    assert node.relation_label == ""


def test_reparent_moves_a_node(db_session, sample_map):
    root = _root(sample_map)
    grandchild = _children(sample_map, _children(sample_map, root)[0])[0]

    services.update_node(grandchild, {"parent_id": root.id})

    assert grandchild.parent_id == root.id


def test_reparent_rejects_a_node_as_its_own_parent(db_session, sample_map):
    root = _root(sample_map)

    with pytest.raises(services.ServiceError):
        services.update_node(root, {"parent_id": root.id})


def test_reparent_rejects_a_cycle(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]

    with pytest.raises(services.ServiceError):
        services.update_node(root, {"parent_id": child.id})


def test_reparent_rejects_an_unknown_parent(db_session, sample_map):
    root = _root(sample_map)

    with pytest.raises(services.ServiceError):
        services.update_node(root, {"parent_id": 999999})


def test_reparent_rejects_detaching_a_non_root_node(db_session, sample_map):
    root = _root(sample_map)
    child = _children(sample_map, root)[0]

    with pytest.raises(services.ServiceError):
        services.update_node(child, {"parent_id": None})


def test_detaching_the_root_node_is_a_no_op(db_session, sample_map):
    root = _root(sample_map)

    services.update_node(root, {"parent_id": None})

    assert root.parent_id is None


def test_delete_node_removes_the_whole_subtree(db_session, sample_map):
    removed = services.delete_node(_root(sample_map))

    assert removed == 3
    assert db.session.query(Node).count() == 0


# --------------------------------------------------------------------------- #
# Serialisation, import and export
# --------------------------------------------------------------------------- #
def test_layout_for_map_and_serialize_map(db_session, sample_map):
    positions = services.layout_for_map(sample_map)
    data = services.serialize_map(sample_map)

    assert len(positions) == 3
    assert len(data["nodes"]) == 3
    assert len(data["positions"]) == 3
    assert data["map"]["title"] == "Test map"


def test_tree_from_nodes_is_nested(db_session, sample_map):
    tree = services.tree_from_nodes(sample_map)

    assert tree["title"] == "Test map"
    assert tree["root"]["text"] == "Central idea"
    assert tree["root"]["children"][0]["text"] == "Child"
    assert tree["root"]["children"][0]["children"][0]["text"] == "Grandchild"
    assert "exported_at" in tree


def test_export_opml_and_parse_round_trip(db_session, sample_map):
    xml = services.export_opml(sample_map)
    parsed = services.parse_opml(xml)

    assert "<opml" in xml
    assert parsed["title"] == "Test map"
    assert parsed["root"]["text"] == "Central idea"
    assert parsed["root"]["children"][0]["text"] == "Child"
    assert parsed["root"]["children"][0]["children"][0]["text"] == "Grandchild"


def test_parse_opml_rejects_broken_xml(db_session):
    with pytest.raises(services.ServiceError):
        services.parse_opml("<not-opml")


def test_parse_opml_rejects_a_missing_body(db_session):
    with pytest.raises(services.ServiceError):
        services.parse_opml("<opml><head></head></opml>")


def test_opml_export_keeps_the_collapsed_flag(db_session, sample_map):
    services.update_node(_root(sample_map), {"collapsed": True})

    xml = services.export_opml(sample_map)

    assert '_collapsed="true"' in xml
    assert services.parse_opml(xml)["root"]["collapsed"] is True


def test_import_map_from_json(db_session):
    payload = {
        "title": "Imported",
        "root": {"text": "Root", "children": [{"text": "Leaf"}]},
    }

    mind_map = services.import_map(payload)

    assert mind_map.title == "Imported"
    assert len(mind_map.nodes) == 2


def test_import_map_from_opml(db_session):
    xml = (
        "<opml version='2.0'><head><title>OPML map</title></head>"
        "<body><outline text='Root'><outline text='Child'/></outline></body></opml>"
    )

    mind_map = services.import_map({"opml": xml})

    assert mind_map.title == "OPML map"
    assert len(mind_map.nodes) == 2


def test_import_map_without_root_creates_a_default_node(db_session):
    mind_map = services.import_map({"title": "Empty"})

    assert len(mind_map.nodes) == 1
    assert mind_map.nodes[0].text == "Central idea"


def test_import_map_keeps_manual_positions(db_session):
    payload = {"title": "Pos", "root": {"text": "Root", "pos_x": 12.0, "pos_y": -4.0}}

    mind_map = services.import_map(payload)

    assert mind_map.nodes[0].pos_x == 12.0
    assert mind_map.nodes[0].pos_y == -4.0


def test_replace_map_tree_rebuilds_the_nodes(db_session, sample_map):
    tree = {"text": "New root", "children": [{"text": "Only child"}]}

    services.replace_map_tree(sample_map, {"title": "Rebuilt", "root": tree})

    assert sample_map.title == "Rebuilt"
    assert len(sample_map.nodes) == 2
    assert services.root_node(sample_map).text == "New root"


def test_replace_map_tree_without_root_creates_a_default_node(db_session, sample_map):
    services.replace_map_tree(sample_map, {"root": None})

    assert len(sample_map.nodes) == 1


def test_replace_map_tree_rejects_a_non_object_root(db_session, sample_map):
    with pytest.raises(services.ServiceError):
        services.replace_map_tree(sample_map, {"root": "not-an-object"})


def test_replace_map_tree_rejects_invalid_children(db_session, sample_map):
    with pytest.raises(services.ServiceError):
        services.replace_map_tree(sample_map, {"root": {"text": "x", "children": "nope"}})


def test_import_map_rejects_a_non_object_root(db_session):
    with pytest.raises(services.ServiceError):
        services.import_map({"title": "bad", "root": ["not", "an", "object"]})


# --------------------------------------------------------------------------- #
# Import and export keep the placement of every node
# --------------------------------------------------------------------------- #
def _placed_map(db_session):
    """A map whose nodes carry the whole placement detail."""
    mind_map = services.create_map("Placed map")
    root = services.root_node(mind_map)
    child = services.create_node(mind_map, {"parent_id": root.id, "text": "Child"})
    placements = {
        root.id: (0.0, 0.0, True, 1, 12.5),
        child.id: (-260.0, 48.0, True, -1, -33.5),
    }
    for node in mind_map.nodes:
        pos_x, pos_y, pinned, side, y_offset = placements[node.id]
        node.pos_x = pos_x
        node.pos_y = pos_y
        node.pinned = pinned
        node.side = side
        node.y_offset = y_offset
    db.session.commit()
    return mind_map


def _placement(node) -> tuple:
    """The whole placement detail of a node."""
    return (node.pos_x, node.pos_y, node.pinned, node.side, node.y_offset)


def test_the_json_export_carries_the_placement_of_every_node(db_session):
    mind_map = _placed_map(db_session)

    tree = services.tree_from_nodes(mind_map)

    def collect(node):
        found = [
            (
                node["text"],
                node["pos_x"],
                node["pos_y"],
                node["pinned"],
                node["side"],
                node["y_offset"],
            )
        ]
        for child in node["children"]:
            found.extend(collect(child))
        return found

    assert collect(tree["root"]) == [
        ("Central idea", 0.0, 0.0, True, 1, 12.5),
        ("Child", -260.0, 48.0, True, -1, -33.5),
    ]


def test_a_json_round_trip_keeps_the_placement_of_every_node(db_session):
    mind_map = _placed_map(db_session)
    exported = services.tree_from_nodes(mind_map)

    imported = services.import_map(exported)

    original = {node.text: _placement(node) for node in mind_map.nodes}
    restored = {node.text: _placement(node) for node in imported.nodes}
    assert restored == original
    # The arrangement survives: the imported nodes stay where they were.
    positions = services.layout_for_map(imported)
    for node in imported.nodes:
        assert positions[node.id] == (node.pos_x, node.pos_y)


def test_the_opml_export_carries_the_placement_of_every_node(db_session):
    mind_map = _placed_map(db_session)

    xml = services.export_opml(mind_map)
    outlines = ET.fromstring(xml).find("body").findall("outline")

    root = outlines[0]
    assert root.get("_posX") == "0.0"
    assert root.get("_posY") == "0.0"
    assert root.get("_pinned") == "true"
    assert root.get("_side") == "1"
    assert root.get("_yOffset") == "12.5"

    child = root.findall("outline")[0]
    assert child.get("_posX") == "-260.0"
    assert child.get("_posY") == "48.0"
    assert child.get("_pinned") == "true"
    assert child.get("_side") == "-1"
    assert child.get("_yOffset") == "-33.5"


def test_an_opml_round_trip_keeps_the_placement_of_every_node(db_session):
    mind_map = _placed_map(db_session)

    xml = services.export_opml(mind_map)
    imported = services.import_map({"opml": xml})

    original = {node.text: _placement(node) for node in mind_map.nodes}
    restored = {node.text: _placement(node) for node in imported.nodes}
    assert restored == original


def test_an_opml_without_positions_still_imports_with_the_automatic_layout(db_session):
    xml = (
        "<opml version='2.0'><head><title>Other tool</title></head>"
        "<body><outline text='Root'><outline text='Child'/></outline></body></opml>"
    )

    imported = services.import_map({"opml": xml})

    assert imported.title == "Other tool"
    # Nothing is pinned: the automatic layout is still in charge.
    assert all(node.pinned is False for node in imported.nodes)
    assert all(node.side == 0 for node in imported.nodes)
    assert all(node.y_offset == 0.0 for node in imported.nodes)
    child = [node for node in imported.nodes if node.text == "Child"][0]
    positions = services.layout_for_map(imported)
    assert positions[child.id] != (0.0, 0.0)


def test_an_opml_with_malformed_positions_falls_back_to_zero(db_session):
    xml = (
        "<opml version='2.0'><head><title>Broken</title></head>"
        "<body><outline text='Root' _posX='abc' _posY='12' _side='x' _yOffset='nope'>"
        "<outline text='Child'/></outline></body></opml>"
    )

    imported = services.import_map({"opml": xml})

    root = services.root_node(imported)
    assert root.pos_x == 0.0
    assert root.pos_y == 12.0
    assert root.side == 0
    assert root.y_offset == 0.0
    assert root.pinned is False


def test_a_json_import_with_malformed_positions_falls_back_to_zero(db_session):
    payload = {
        "title": "Broken",
        "root": {"text": "Root", "pos_x": "abc", "pos_y": "7", "side": "x", "y_offset": "nope"},
    }

    imported = services.import_map(payload)

    root = services.root_node(imported)
    assert root.pos_x == 0.0
    assert root.pos_y == 7.0
    assert root.side == 0
    assert root.y_offset == 0.0


# --------------------------------------------------------------------------- #
# The specification importer and its metadata
# --------------------------------------------------------------------------- #
def _node(mind_map, text):
    return [node for node in mind_map.nodes if node.text == text][0]


def test_import_spec_persists_the_metadata(db_session):
    spec = {
        "label": "Mi vida",
        "branches": [
            {
                "label": "Habitos",
                "side": "left",
                "color": "#E53935",
                "children": [
                    {
                        "label": "Dormir 8 Horas, desde 9 pm",
                        "type": "task",
                        "checked": True,
                        "frequency": "daily",
                        "metric": "8 horas",
                        "dueDate": "2026-12-31",
                        "note": "Cada noche",
                        "url": "https://example.test",
                        "image": "photo.png",
                        "attachment": "plan.pdf",
                        "fontSize": 18,
                        "fontWeight": 700,
                        "relationTo": 3,
                        "relationLabel": "depends on",
                    }
                ],
            }
        ],
    }

    mind_map = services.import_spec(spec)

    node = _node(mind_map, "Dormir 8 Horas, desde 9 pm")
    assert node.type == "task"
    assert node.checked is True
    assert node.frequency == "daily"
    assert node.metric == "8 horas"
    assert node.due_date == "2026-12-31"
    assert node.note == "Cada noche"
    assert node.url == "https://example.test"
    assert node.image == "photo.png"
    assert node.attachment == "plan.pdf"
    assert node.font_size == 18.0
    assert node.font_weight == 700
    assert node.relation_to == 3
    assert node.relation_label == "depends on"


def test_import_spec_accepts_the_snake_case_aliases(db_session):
    spec = {
        "label": "Mi vida",
        "branches": [
            {
                "label": "Habitos",
                "children": [
                    {
                        "label": "Gym todos los dias",
                        "due_date": "2026-01-01",
                        "font_size": 12,
                        "font_weight": 400,
                        "relation_to": 2,
                        "relation_label": "blocks",
                    }
                ],
            }
        ],
    }

    mind_map = services.import_spec(spec)

    node = _node(mind_map, "Gym todos los dias")
    assert node.due_date == "2026-01-01"
    assert node.font_size == 12.0
    assert node.font_weight == 400
    assert node.relation_to == 2
    assert node.relation_label == "blocks"


def test_import_spec_persists_the_selected_flag(db_session):
    spec = {
        "label": "Mi vida",
        "branches": [
            {
                "label": "Salud",
                "children": [
                    {
                        "label": "Fisica",
                        "selected": True,
                        "children": [{"label": "Dientes"}],
                    }
                ],
            }
        ],
    }

    mind_map = services.import_spec(spec)

    assert _node(mind_map, "Fisica").selected is True
    assert _node(mind_map, "Dientes").selected is False


def test_import_spec_persists_the_metadata_of_a_branch(db_session):
    spec = {
        "label": "Mi vida",
        "branches": [
            {"label": "Profesional", "type": "note", "frequency": "weekly", "note": "A branch"}
        ],
    }

    mind_map = services.import_spec(spec)

    branch = _node(mind_map, "Profesional")
    assert branch.type == "note"
    assert branch.frequency == "weekly"
    assert branch.note == "A branch"


def test_import_spec_ignores_the_unknown_keys(db_session):
    spec = {
        "label": "Mi vida",
        "branches": [
            {"label": "Salud", "children": [{"label": "Fisica", "multiline": False, "level": 2}]}
        ],
    }

    mind_map = services.import_spec(spec)

    assert _node(mind_map, "Fisica").text == "Fisica"


# --------------------------------------------------------------------------- #
# Seeding the bundled Mi vida map
# --------------------------------------------------------------------------- #
def test_seed_mi_vida_if_empty_creates_the_map(db_session):
    map_id = services.seed_mi_vida_if_empty()

    assert map_id is not None
    mind_map = services.get_map(map_id)
    assert mind_map.title == "Mi vida"
    assert len(mind_map.nodes) > 1
    # The seeded map carries the metadata of the specification.
    fisica = _node(mind_map, "Fisica")
    assert fisica.selected is True
    assert _node(mind_map, "Estudio mercado casas, aptos").type == "task"
    assert _node(mind_map, "Gym todos los dias").frequency == "daily"


def test_seed_mi_vida_if_empty_does_nothing_when_a_map_exists(db_session, sample_map):
    assert services.seed_mi_vida_if_empty() is None

    assert db.session.query(MindMap).count() == 1


def test_seed_mi_vida_if_empty_without_the_data_file(db_session, monkeypatch, tmp_path):
    monkeypatch.setattr(services, "MI_VIDA_FILE", tmp_path / "missing.json")

    assert services.seed_mi_vida_if_empty() is None
    assert db.session.query(MindMap).count() == 0


def test_the_seed_cli_command_imports_the_map(app):
    runner = app.test_cli_runner()

    result = runner.invoke(args=["seed-mi-vida"])

    assert result.exit_code == 0
    assert "Seeded" in result.output
    assert services.list_maps()[0].title == "Mi vida"


def test_the_seed_cli_command_is_a_no_op_with_a_map(app, sample_map):
    runner = app.test_cli_runner()

    result = runner.invoke(args=["seed-mi-vida"])

    assert result.exit_code == 0
    assert len(services.list_maps()) == 1


def test_a_new_node_is_pinned_so_the_arrangement_stays_manual(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Manual"})

    # The node is placed once and then it stays exactly where it is.
    assert node.pinned is True
    assert node.pos_x != 0 or node.pos_y != 0


def test_a_node_with_an_explicit_position_keeps_it(db_session, sample_map):
    node = services.create_node(sample_map, {"text": "Placed", "pos_x": 12.0, "pos_y": -34.0})

    assert node.pos_x == 12.0
    assert node.pos_y == -34.0
    assert node.pinned is True


# --------------------------------------------------------------------------- #
# A new node only touches itself
# --------------------------------------------------------------------------- #
def _branched_map(db_session):
    """A map with a branch on the right of the centre and one on the left."""
    mind_map = services.create_map("Branched")
    root = _root(mind_map)
    right = services.create_node(mind_map, {"parent_id": root.id, "text": "Right"})
    left = services.create_node(mind_map, {"parent_id": root.id, "text": "Left"})
    # The branches are dragged to the two sides of the central topic.
    services.update_node(right, {"pos_x": 300.0, "pos_y": 0.0, "pinned": True})
    services.update_node(left, {"pos_x": -300.0, "pos_y": 0.0, "pinned": True})
    return mind_map, root, right, left


def _placement(node):
    """Everything about a node that must not change when a node is added."""
    return (node.pos_x, node.pos_y, node.pinned, node.side, node.y_offset)


def test_adding_a_child_leaves_every_other_node_exactly_where_it_was(
    db_session, sample_map
):
    before = {node.id: _placement(node) for node in sample_map.nodes}

    node = services.create_node(
        sample_map, {"parent_id": _root(sample_map).id, "text": "New"}
    )

    after = {
        other.id: _placement(other)
        for other in sample_map.nodes
        if other.id != node.id
    }
    assert after == {key: value for key, value in before.items() if key != node.id}


def test_adding_a_child_does_not_move_the_other_nodes_of_the_layout(
    db_session, sample_map
):
    before = services.layout_for_map(sample_map)

    services.create_node(sample_map, {"parent_id": _root(sample_map).id, "text": "New"})

    after = services.layout_for_map(sample_map)
    for node_id, position in before.items():
        assert after[node_id] == pytest.approx(position)


def test_a_new_child_lands_to_the_right_of_a_parent_on_the_right_branch(db_session):
    mind_map, root, right, left = _branched_map(db_session)

    node = services.create_node(mind_map, {"parent_id": right.id, "text": "Right child"})

    # 300px from the centre of the parent: the width of a node, the gap of
    # the layout and a little extra room.
    assert node.pos_x == pytest.approx(600.0)
    assert node.pos_y == pytest.approx(44.0)


def test_a_new_child_lands_to_the_left_of_a_parent_on_the_left_branch(db_session):
    mind_map, root, right, left = _branched_map(db_session)

    node = services.create_node(mind_map, {"parent_id": left.id, "text": "Left child"})

    assert node.pos_x == pytest.approx(-600.0)
    assert node.pos_y == pytest.approx(44.0)


def test_a_new_child_lands_under_the_children_the_parent_already_has(db_session):
    mind_map, root, right, left = _branched_map(db_session)

    first = services.create_node(mind_map, {"parent_id": right.id, "text": "First"})
    second = services.create_node(mind_map, {"parent_id": right.id, "text": "Second"})

    assert first.pos_y == pytest.approx(44.0)
    assert second.pos_y == pytest.approx(88.0)
    assert second.pos_x == pytest.approx(first.pos_x)


def test_the_children_of_the_central_topic_go_to_the_right(db_session, sample_map):
    node = services.create_node(
        sample_map, {"parent_id": _root(sample_map).id, "text": "New"}
    )

    assert node.pos_x == pytest.approx(300.0)


def test_a_new_child_follows_the_stored_side_of_its_branch(db_session):
    mind_map, root, right, left = _branched_map(db_session)
    # The branch sits on the axis of the central topic, so only the side it
    # remembers tells which way its child goes.
    services.update_node(left, {"pos_x": 0.0, "pos_y": 0.0, "side": -1})

    node = services.create_node(mind_map, {"parent_id": left.id, "text": "Left child"})

    assert node.pos_x == pytest.approx(-300.0)
    assert node.pos_y == pytest.approx(44.0)


def test_a_branch_without_a_side_sends_its_child_to_the_right(db_session):
    mind_map, root, right, left = _branched_map(db_session)
    # The branch sits on the axis of the central topic and remembers no side.
    services.update_node(left, {"pos_x": 0.0, "pos_y": 0.0})

    node = services.create_node(mind_map, {"parent_id": left.id, "text": "Child"})

    assert node.pos_x == pytest.approx(300.0)


def test_a_new_child_keeps_the_place_the_payload_asks_for(db_session, sample_map):
    node = services.create_node(
        sample_map,
        {"parent_id": _root(sample_map).id, "text": "Placed", "pos_x": 12.0, "pos_y": -34.0},
    )

    assert node.pos_x == 12.0
    assert node.pos_y == -34.0
    assert node.pinned is True
