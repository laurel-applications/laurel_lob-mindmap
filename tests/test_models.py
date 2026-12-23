from app.extensions import db
from app.models import MindMap, Node


def test_defaults_are_applied(db_session):
    mind_map = MindMap()
    db_session.add(mind_map)
    db_session.flush()

    node = Node(map_id=mind_map.id)
    mind_map.nodes.append(node)
    db_session.commit()

    assert mind_map.title == "Untitled map"
    assert mind_map.viewport_x == 0.0
    assert mind_map.viewport_y == 0.0
    assert mind_map.viewport_zoom == 1.0
    assert mind_map.created_at is not None
    assert mind_map.updated_at is not None

    assert node.text == "New idea"
    assert node.color == "#FFFFFF"
    assert node.text_color == "#1F2933"
    assert node.edge_color == "#9AA5B1"
    assert node.pos_x == 0.0
    assert node.pos_y == 0.0
    assert node.collapsed is False
    assert node.sort_order == 0
    assert node.parent_id is None


def test_to_dict_serialises_map_and_node(db_session):
    mind_map = MindMap(title="Serialised")
    db_session.add(mind_map)
    db_session.flush()
    node = Node(map_id=mind_map.id, text="Child")
    mind_map.nodes.append(node)
    db_session.commit()

    map_data = mind_map.to_dict()
    node_data = node.to_dict()

    assert map_data["id"] == mind_map.id
    assert map_data["title"] == "Serialised"
    assert map_data["node_count"] == 1
    assert map_data["created_at"].startswith("20")

    assert node_data["id"] == node.id
    assert node_data["map_id"] == mind_map.id
    assert node_data["text"] == "Child"
    assert node_data["parent_id"] is None
    assert "pos_x" in node_data and "collapsed" in node_data


def test_deleting_a_map_removes_its_nodes(db_session):
    mind_map = MindMap(title="Doomed")
    db_session.add(mind_map)
    db_session.flush()
    node = Node(map_id=mind_map.id)
    mind_map.nodes.append(node)
    db_session.commit()

    db_session.delete(mind_map)
    db_session.commit()

    assert db_session.get(MindMap, mind_map.id) is None
    assert db_session.query(Node).count() == 0


def test_node_parent_relationship(db_session):
    mind_map = MindMap()
    db_session.add(mind_map)
    db_session.flush()
    root = Node(map_id=mind_map.id, text="root")
    mind_map.nodes.append(root)
    db_session.flush()
    child = Node(map_id=mind_map.id, text="child")
    mind_map.nodes.append(child)
    child.parent = root
    db_session.commit()

    assert child.parent_id == root.id
    assert root.children == [child]
    assert child.map.id == mind_map.id


def test_repr_identifies_the_rows(db_session):
    mind_map = MindMap(title="Repr")
    db_session.add(mind_map)
    db_session.flush()
    node = Node(map_id=mind_map.id, text="repr node")
    mind_map.nodes.append(node)
    db_session.commit()

    assert "MindMap" in repr(mind_map)
    assert "Repr" in repr(mind_map)
    assert "Node" in repr(node)
    assert "repr node" in repr(node)
