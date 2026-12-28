"""Business logic for mind maps: maps, nodes, import and export."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from . import layout as layout_mod
from .colors import auto_branch_colors, derive_edge_color
from .extensions import db
from .models import MapComment, MindMap, Node, utcnow

DEFAULT_NODE_COLOR = "#FFFFFF"
DEFAULT_TEXT_COLOR = "#1F2933"
DEFAULT_EDGE_COLOR = "#9AA5B1"
COLOR_FIELDS = ("color", "text_color", "edge_color")
COMMENT_MAX_LENGTH = 500

# The room a new node keeps from its parent: the width of a node, the gap of
# the layout and a little extra margin so the label does not touch the
# connector.
NEW_NODE_MARGIN = 30.0
# The vertical step of the children of a node: the new one lands under the
# children the parent already has.
NEW_NODE_V_STEP = 44.0

# The map that ships with the application.
MI_VIDA_FILE = Path(__file__).resolve().parent / "data" / "mi-vida.json"

# The metadata a node carries: the fields that turn a leaf into a task.
METADATA_FIELDS = (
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
METADATA_STRING_FIELDS = (
    "type",
    "due_date",
    "metric",
    "frequency",
    "note",
    "url",
    "attachment",
    "image",
    "relation_label",
)
METADATA_BOOL_FIELDS = ("checked", "selected")
METADATA_FLOAT_FIELDS = ("font_size",)
METADATA_INT_FIELDS = ("font_weight",)

# The keys of the specification format that carry the task metadata. Every
# field accepts a camelCase alias (the format of the design tool) and a
# snake_case one (the format of the API).
METADATA_ALIASES: dict[str, tuple[str, ...]] = {
    "type": ("type",),
    "checked": ("checked",),
    "due_date": ("dueDate", "due_date"),
    "metric": ("metric",),
    "frequency": ("frequency",),
    "selected": ("selected",),
    "note": ("note",),
    "url": ("url",),
    "image": ("image",),
    "attachment": ("attachment",),
    "font_size": ("fontSize", "font_size"),
    "font_weight": ("fontWeight", "font_weight"),
    "relation_to": ("relationTo", "relation_to"),
    "relation_label": ("relationLabel", "relation_label"),
}


class ServiceError(Exception):
    """Raised when a service operation is not allowed."""


# --------------------------------------------------------------------------- #
# Maps
# --------------------------------------------------------------------------- #
def create_map(title: str = "Untitled map") -> MindMap:
    title = (title or "").strip() or "Untitled map"
    mind_map = MindMap(title=title)
    root = Node(
        text="Central idea",
        color=DEFAULT_NODE_COLOR,
        text_color=DEFAULT_TEXT_COLOR,
        edge_color=DEFAULT_EDGE_COLOR,
        sort_order=0,
    )
    mind_map.nodes.append(root)
    db.session.add(mind_map)
    db.session.commit()
    return mind_map


def list_maps() -> list[MindMap]:
    return list(db.session.scalars(select(MindMap).order_by(MindMap.updated_at.desc())).all())


def get_map(map_id: int) -> MindMap | None:
    return db.session.get(MindMap, map_id)


def update_map(mind_map: MindMap, payload: dict) -> MindMap:
    if "title" in payload:
        title = str(payload["title"] or "").strip()
        mind_map.title = title or mind_map.title
    for field in ("viewport_x", "viewport_y", "viewport_zoom"):
        if field in payload and payload[field] is not None:
            setattr(mind_map, field, float(payload[field]))
    db.session.commit()
    return mind_map


def delete_map(mind_map: MindMap) -> None:
    db.session.delete(mind_map)
    db.session.commit()


def duplicate_map(mind_map: MindMap) -> MindMap:
    """Copy a map: the same tree, the same comments and a title that says so.

    The copy travels through the export tree and the importer, so every
    detail of the original (colours, task metadata, placement, comments and
    their timestamps) comes along. The source map is never touched.
    """
    payload = tree_from_nodes(mind_map)
    payload["title"] = _copy_title(mind_map.title)
    copy = import_map(payload)
    # The copy opens on the same view as the original.
    copy.viewport_x = mind_map.viewport_x
    copy.viewport_y = mind_map.viewport_y
    copy.viewport_zoom = mind_map.viewport_zoom
    db.session.commit()
    return copy


def _copy_title(title: str) -> str:
    """A free title for a copy: ``<title> (copy)``, ``<title> (copy 2)``, ..."""
    base = (title or "").strip() or "Untitled map"
    index = 1
    while True:
        suffix = " (copy)" if index == 1 else f" (copy {index})"
        # The title column holds 200 characters: the suffix always fits.
        candidate = base[: max(1, 200 - len(suffix))] + suffix
        if not _title_taken(candidate):
            return candidate
        index += 1


def _title_taken(title: str) -> bool:
    """Whether a map already carries this title."""
    found = db.session.scalars(
        select(MindMap.id).where(MindMap.title == title).limit(1)
    ).first()
    return found is not None


# --------------------------------------------------------------------------- #
# Comments
# --------------------------------------------------------------------------- #
def get_comment(comment_id: int) -> MapComment | None:
    return db.session.get(MapComment, comment_id)


def list_comments(mind_map: MindMap) -> list[MapComment]:
    """Comments of a map, newest first."""
    return list(
        db.session.scalars(
            select(MapComment)
            .where(MapComment.map_id == mind_map.id)
            .order_by(MapComment.created_at.desc(), MapComment.id.desc())
        ).all()
    )


def add_comment(mind_map: MindMap, payload: dict) -> MapComment:
    description = str((payload or {}).get("description") or "").strip()
    if not description:
        raise ServiceError("comment description cannot be empty")
    if len(description) > COMMENT_MAX_LENGTH:
        raise ServiceError(f"comment description cannot exceed {COMMENT_MAX_LENGTH} characters")
    comment = MapComment(map_id=mind_map.id, description=description)
    db.session.add(comment)
    db.session.commit()
    return comment


def delete_comment(comment: MapComment) -> None:
    db.session.delete(comment)
    db.session.commit()


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def get_node(node_id: int) -> Node | None:
    return db.session.get(Node, node_id)


def root_node(mind_map: MindMap) -> Node | None:
    for node in mind_map.nodes:
        if node.parent_id is None:
            return node
    return mind_map.nodes[0] if mind_map.nodes else None


def create_node(mind_map: MindMap, payload: dict) -> Node:
    parent_id = payload.get("parent_id")
    if parent_id is None:
        # No explicit parent: attach to the root, or start a new root when the
        # map has no root node yet.
        parent = root_node(mind_map)
    else:
        parent = get_node(int(parent_id))
        if parent is None or parent.map_id != mind_map.id:
            raise ServiceError("parent node not found in this map")

    parent_key = parent.id if parent is not None else None
    siblings = [n for n in mind_map.nodes if n.parent_id == parent_key]
    sort_order = payload.get("sort_order")
    if sort_order is None:
        sort_order = (max((n.sort_order for n in siblings), default=-1)) + 1

    # The place of the new node: next to its parent, on the side of the
    # branch of that parent. It is computed before the node joins the map, so
    # the node does not count itself among the children of its parent.
    if "pos_x" in payload or "pos_y" in payload:
        pos_x = float(payload.get("pos_x") or 0.0)
        pos_y = float(payload.get("pos_y") or 0.0)
    elif parent is not None:
        pos_x, pos_y = _new_node_position(mind_map, parent)
    else:
        # A map without a central topic: the new node becomes the new centre.
        pos_x, pos_y = 0.0, 0.0

    node = Node(
        map_id=mind_map.id,
        text=str(payload.get("text") or "New idea").strip() or "New idea",
        color=str(payload.get("color") or DEFAULT_NODE_COLOR),
        text_color=str(payload.get("text_color") or DEFAULT_TEXT_COLOR),
        edge_color=str(payload.get("edge_color") or DEFAULT_EDGE_COLOR),
        pos_x=pos_x,
        pos_y=pos_y,
        collapsed=bool(payload.get("collapsed")),
        sort_order=int(sort_order),
        **_metadata_kwargs(payload),
    )
    node.parent = parent
    mind_map.nodes.append(node)
    db.session.flush()

    # Colours are assigned automatically: the user never picks the connector
    # colour by hand. A new node inherits the colour of its branch, and only a
    # node without a branch colour of its own (a plain map whose root still
    # carries the default white) gets an automatic hue.
    if not payload.get("color"):
        if parent is not None and _has_branch_colour(parent):
            node.color = parent.color
            node.edge_color = str(payload.get("edge_color") or parent.edge_color)
        else:
            auto_fill, auto_line = auto_branch_colors(node.id or 1)
            node.color = auto_fill
            node.edge_color = str(payload.get("edge_color") or auto_line)
    elif not payload.get("edge_color"):
        node.edge_color = derive_edge_color(node.color)

    db.session.commit()
    _pin_new_node(node)
    return node


def _pin_new_node(node: Node) -> None:
    """Pin a new node: the arrangement is manual.

    The node was already placed next to its parent; pinning it means the
    automatic layout never touches it again. Nothing else in the map moves:
    the node only writes itself.
    """
    node.pinned = True
    db.session.commit()


def _new_node_position(mind_map: MindMap, parent: Node) -> tuple[float, float]:
    """Where the next child of ``parent`` lands.

    The child goes to the side of the branch of its parent, a little further
    than the horizontal gap of the layout, and under the children the parent
    already has. The rule is the one the browser applies optimistically
    (``directionOf`` in ``editor.js``), so the node never jumps.
    """
    side = _branch_side(mind_map, parent)
    children = [node for node in mind_map.nodes if node.parent_id == parent.id]
    x = parent.pos_x + side * (layout_mod.NODE_WIDTH + layout_mod.H_GAP + NEW_NODE_MARGIN)
    y = parent.pos_y + (len(children) + 1) * NEW_NODE_V_STEP
    return (x, y)


def _branch_side(mind_map: MindMap, parent: Node) -> int:
    """The side of the branch a node belongs to: ``1`` right, ``-1`` left.

    The rule is the one of the browser (``directionOf`` in ``editor.js``): the
    position against the central topic decides, and the side the branch
    remembers is the fallback. The children of the central topic go to the
    right.
    """
    root = root_node(mind_map)
    if root is None or parent is None or parent.id == root.id:
        return 1
    if abs(parent.pos_x - root.pos_x) > 1:
        return -1 if parent.pos_x < root.pos_x else 1
    side = _stored_side(mind_map, parent)
    if side:
        return side
    return -1 if parent.pos_x < root.pos_x else 1


def _stored_side(mind_map: MindMap, parent: Node) -> int:
    """The side a node (or its branch) remembers: ``0`` when none does."""
    by_id = {node.id: node for node in mind_map.nodes}
    current = parent
    while current is not None and current.parent_id is not None:
        if current.side:
            return int(current.side)
        current = by_id.get(current.parent_id)
    return 0


def _has_branch_colour(node: Node | None) -> bool:
    """Tell whether a node carries a branch colour of its own.

    The default white is not a branch colour: it is what a plain map uses for
    its central topic, and a child of a plain central topic must get an
    automatic hue instead of inheriting white.
    """
    if node is None:
        return False
    return str(node.color or "").strip().upper() != DEFAULT_NODE_COLOR.upper()


def _metadata_kwargs(payload: dict) -> dict:
    """Read the task metadata of a payload into model keyword arguments.

    Only the fields that the payload carries are returned, so the model keeps
    its own default for the rest.
    """
    values: dict = {}
    for field in METADATA_FIELDS:
        if field not in payload:
            continue
        values[field] = _metadata_value(field, payload[field])
    return values


def _metadata_value(field: str, value):
    """Convert one metadata value to the type of its column."""
    if field in METADATA_STRING_FIELDS:
        return str(value or "")
    if field in METADATA_BOOL_FIELDS:
        return bool(value)
    if field in METADATA_FLOAT_FIELDS:
        return float(value or 0.0)
    if field in METADATA_INT_FIELDS:
        return int(value or 0)
    if field == "relation_to":
        return int(value) if value is not None else None
    return value


def _spec_metadata_kwargs(data: dict) -> dict:
    """Read the metadata of a node of the specification format.

    The keys of the specification are camelCase (``dueDate``, ``fontSize``);
    the snake_case spelling of the API is accepted as well. Unknown keys are
    ignored.
    """
    values: dict = {}
    for field, aliases in METADATA_ALIASES.items():
        value = _first_alias(data, aliases)
        if value is None:
            continue
        values[field] = _metadata_value(field, value)
    return values


def _first_alias(data: dict, aliases: tuple[str, ...]):
    """The first alias that the data carries with a value."""
    for alias in aliases:
        if alias in data and data[alias] is not None:
            return data[alias]
    return None


def update_positions(mind_map: MindMap, items) -> list[Node]:
    """Apply a batch of manual positions (used after a drag)."""
    updated: list[Node] = []
    for item in items or []:
        if not isinstance(item, dict) or "id" not in item:
            continue
        node = get_node(int(item["id"]))
        if node is None or node.map_id != mind_map.id:
            continue
        if item.get("pos_x") is not None:
            node.pos_x = float(item["pos_x"])
        if item.get("pos_y") is not None:
            node.pos_y = float(item["pos_y"])
        if "pinned" in item:
            node.pinned = bool(item["pinned"])
        updated.append(node)
    db.session.commit()
    return updated


def auto_arrange(mind_map: MindMap) -> MindMap:
    """Release every pinned node and let the automatic layout take over again.

    The side each branch belongs to is kept: it is an explicit choice of the
    user. What is released is the free placement, so the tree becomes tidy
    again on both sides of the centre.
    """
    for node in mind_map.nodes:
        node.pinned = False
        node.pos_x = 0.0
        node.pos_y = 0.0
    db.session.commit()
    return mind_map


def flip_node(node: Node) -> Node:
    """Promote a second level node: it becomes the root, its parent a child.

    This is the classic mind map gesture: dropping a branch to the left of the
    central topic turns the branch into the new central topic. Only direct
    children of the root may be flipped, deeper levels keep their hierarchy.
    """
    parent = node.parent
    if parent is None:
        raise ServiceError("only a child node can be flipped")
    if parent.parent_id is not None:
        raise ServiceError("only second level nodes can be flipped")

    node.parent = None
    node.sort_order = 0
    db.session.flush()
    parent.parent = node
    parent.sort_order = 0
    db.session.commit()
    return node


def descendant_ids(node: Node) -> list[int]:
    """Ids of every node below ``node`` (excluding the node itself)."""
    children: dict[int, list[int]] = defaultdict(list)
    for candidate in node.map.nodes:
        if candidate.parent_id is not None:
            children[candidate.parent_id].append(candidate.id)
    found: list[int] = []
    stack = list(children.get(node.id, []))
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(children.get(current, []))
    return found


def update_node(node: Node, payload: dict) -> Node:
    if "text" in payload:
        text = str(payload["text"] or "").strip()
        node.text = text or node.text
    if "color" in payload and payload["color"]:
        node.color = str(payload["color"])
        # Keep the connector in sync with the node unless it was given.
        if not payload.get("edge_color"):
            node.edge_color = derive_edge_color(node.color)
    for field in COLOR_FIELDS:
        if field in payload and payload[field] and field != "color":
            setattr(node, field, str(payload[field]))
    if "collapsed" in payload:
        node.collapsed = bool(payload["collapsed"])
    if "pinned" in payload:
        node.pinned = bool(payload["pinned"])
    if "side" in payload and payload["side"] is not None:
        node.side = int(payload["side"])
    if "y_offset" in payload and payload["y_offset"] is not None:
        node.y_offset = float(payload["y_offset"])
    for field in ("pos_x", "pos_y"):
        if field in payload and payload[field] is not None:
            setattr(node, field, float(payload[field]))
    if "sort_order" in payload and payload["sort_order"] is not None:
        node.sort_order = int(payload["sort_order"])
    if "parent_id" in payload:
        _apply_reparent(node, payload["parent_id"])
    _apply_metadata(node, payload)
    db.session.commit()
    return node


def _apply_metadata(node: Node, payload: dict) -> None:
    """Apply the task metadata of a payload to a node.

    An empty value is a meaningful update: it clears the field instead of
    being ignored.
    """
    for field, value in _metadata_kwargs(payload).items():
        setattr(node, field, value)


def _apply_reparent(node: Node, parent_id) -> None:
    if parent_id is None:
        if node.parent_id is not None:
            raise ServiceError("only the root node can be detached")
        return
    parent = get_node(int(parent_id))
    if parent is None or parent.map_id != node.map_id:
        raise ServiceError("parent node not found in this map")
    if parent.id == node.id:
        raise ServiceError("a node cannot be its own parent")
    if parent.id in descendant_ids(node):
        raise ServiceError("a node cannot be moved into its own subtree")
    node.parent = parent


def node_depths(mind_map: MindMap) -> dict[int, int]:
    """Depth of every node of a map (root = 0)."""
    by_parent: dict[int | None, list[Node]] = defaultdict(list)
    for node in mind_map.nodes:
        by_parent[node.parent_id].append(node)
    depths: dict[int, int] = {}

    def walk(node: Node, depth: int) -> None:
        depths[node.id] = depth
        for child in by_parent.get(node.id, []):
            walk(child, depth + 1)

    for root in by_parent.get(None, []):
        walk(root, 0)
    for node in mind_map.nodes:
        depths.setdefault(node.id, 0)
    return depths


def delete_node(node: Node) -> int:
    """Delete a node and its whole subtree. Returns the number of removed nodes."""
    descendants = set(descendant_ids(node))
    victims = [node] + [n for n in node.map.nodes if n.id in descendants]
    depths = node_depths(node.map)
    # Deepest first: every child is already gone when its parent is deleted.
    victims.sort(key=lambda n: depths.get(n.id, 0), reverse=True)
    for victim in victims:
        db.session.delete(victim)
    db.session.commit()
    return len(victims)


# --------------------------------------------------------------------------- #
# Serialisation
# --------------------------------------------------------------------------- #
def layout_for_map(mind_map: MindMap) -> dict[int, tuple[float, float]]:
    nodes = [
        {
            "id": n.id,
            "parent_id": n.parent_id,
            "sort_order": n.sort_order,
            "text": n.text,
            "pos_x": n.pos_x,
            "pos_y": n.pos_y,
            "pinned": n.pinned,
            "side": n.side,
            "y_offset": n.y_offset,
            "collapsed": n.collapsed,
        }
        for n in mind_map.nodes
    ]
    return layout_mod.layout_tree(nodes)


def serialize_map(mind_map: MindMap) -> dict:
    return {
        "map": mind_map.to_dict(),
        "nodes": [n.to_dict() for n in mind_map.nodes],
        "positions": {
            str(node_id): {"x": pos[0], "y": pos[1]}
            for node_id, pos in layout_for_map(mind_map).items()
        },
        "comments": [c.to_dict() for c in list_comments(mind_map)],
    }


def tree_from_nodes(mind_map: MindMap) -> dict:
    """Nested representation of the map, used by export and import."""
    by_parent: dict[int | None, list[Node]] = defaultdict(list)
    for node in mind_map.nodes:
        by_parent[node.parent_id].append(node)
    for bucket in by_parent.values():
        bucket.sort(key=lambda n: (n.sort_order, n.id))

    def build(node: Node) -> dict:
        data = {
            "text": node.text,
            "color": node.color,
            "text_color": node.text_color,
            "edge_color": node.edge_color,
            "collapsed": node.collapsed,
            "pos_x": node.pos_x,
            "pos_y": node.pos_y,
            # The whole placement travels with the tree: an imported map has
            # to look exactly like the exported one.
            "pinned": bool(node.pinned),
            "side": int(node.side or 0),
            "y_offset": float(node.y_offset or 0.0),
            "sort_order": node.sort_order,
            "children": [build(child) for child in by_parent.get(node.id, [])],
        }
        # The task metadata is part of the tree: it must survive an export.
        for field in METADATA_FIELDS:
            data[field] = getattr(node, field)
        return data

    roots = by_parent.get(None, [])
    return {
        "title": mind_map.title,
        "root": build(roots[0]) if roots else None,
        "comments": [
            {
                "description": comment.description,
                "created_at": comment.created_at.isoformat() if comment.created_at else None,
            }
            for comment in list_comments(mind_map)
        ],
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }


def _outline(node: dict) -> ET.Element:
    outline = ET.Element(
        "outline",
        {
            "text": node.get("text", ""),
            "_color": node.get("color", DEFAULT_NODE_COLOR),
            "_textColor": node.get("text_color", DEFAULT_TEXT_COLOR),
            "_edgeColor": node.get("edge_color", DEFAULT_EDGE_COLOR),
            # The placement of the node travels with the outline, so an OPML
            # round trip gives back the exact arrangement of the map.
            "_posX": str(_number(node.get("pos_x"))),
            "_posY": str(_number(node.get("pos_y"))),
            "_pinned": "true" if node.get("pinned") else "false",
            "_side": str(_side_number(node.get("side"))),
            "_yOffset": str(_number(node.get("y_offset"))),
        },
    )
    if node.get("collapsed"):
        outline.set("_collapsed", "true")
    for child in node.get("children", []):
        outline.append(_outline(child))
    return outline


def export_opml(mind_map: MindMap) -> str:
    opml = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = mind_map.title
    comments_el = ET.SubElement(head, "comments")
    for comment in list_comments(mind_map):
        ET.SubElement(
            comments_el,
            "comment",
            {
                "description": comment.description,
                "created_at": comment.created_at.isoformat() if comment.created_at else "",
            },
        )
    body = ET.SubElement(opml, "body")
    tree = tree_from_nodes(mind_map)
    if tree["root"]:
        body.append(_outline(tree["root"]))
    return ET.tostring(opml, encoding="unicode", xml_declaration=True)


def _outline_to_dict(outline: ET.Element) -> dict:
    return {
        "text": outline.get("text", ""),
        "color": outline.get("_color", DEFAULT_NODE_COLOR),
        "text_color": outline.get("_textColor", DEFAULT_TEXT_COLOR),
        "edge_color": outline.get("_edgeColor", DEFAULT_EDGE_COLOR),
        "collapsed": outline.get("_collapsed", "false") == "true",
        # The placement is optional: an OPML of another tool simply has none,
        # and then the automatic layout is still in charge.
        "pos_x": _number(outline.get("_posX")),
        "pos_y": _number(outline.get("_posY")),
        "pinned": outline.get("_pinned", "false") == "true",
        "side": _side_number(outline.get("_side")),
        "y_offset": _number(outline.get("_yOffset")),
        "children": [_outline_to_dict(child) for child in outline.findall("outline")],
    }


def parse_opml(xml_text: str) -> dict:
    """Parse an OPML document into ``{"title": str, "root": dict | None}``."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:  # pragma: no cover - exercised through the API
        raise ServiceError(f"invalid OPML: {exc}") from exc
    body = root.find("body")
    if body is None:
        raise ServiceError("invalid OPML: missing <body>")
    title_el = root.find("head/title")
    title = (title_el.text or "Untitled map") if title_el is not None else "Untitled map"
    comments = [
        {
            "description": comment_el.get("description", ""),
            "created_at": comment_el.get("created_at", ""),
        }
        for comment_el in root.findall("head/comments/comment")
    ]
    outlines = body.findall("outline")
    root_node = _outline_to_dict(outlines[0]) if outlines else None
    return {"title": title, "root": root_node, "comments": comments}


def import_map(payload: dict) -> MindMap:
    """Create a map from an exported JSON payload or an OPML string."""
    if "opml" in payload:
        parsed = parse_opml(str(payload["opml"]))
    else:
        parsed = {
            "title": str(payload.get("title") or "Untitled map"),
            "root": payload.get("root"),
            "comments": payload.get("comments"),
        }
    root_data = parsed.get("root")
    if root_data is not None and not isinstance(root_data, dict):
        raise ServiceError("root must be an object")
    mind_map = MindMap(title=str(parsed.get("title") or "Untitled map").strip() or "Untitled map")
    db.session.add(mind_map)
    db.session.flush()

    if root_data:
        root = _build_node_tree(mind_map, root_data, None)
        mind_map.nodes.append(root)
    else:
        mind_map.nodes.append(
            Node(text="Central idea", color=DEFAULT_NODE_COLOR,
                 text_color=DEFAULT_TEXT_COLOR, edge_color=DEFAULT_EDGE_COLOR, sort_order=0)
        )
    _import_comments(mind_map, parsed.get("comments"))
    db.session.commit()
    return mind_map


def _parse_comment_timestamp(value) -> datetime | None:
    """Parse an ISO timestamp into a naive UTC datetime, or ``None``."""
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _import_comments(mind_map: MindMap, raw_comments) -> None:
    """Restore the comments of an exported map, skipping malformed entries."""
    if not isinstance(raw_comments, list):
        return
    for entry in raw_comments:
        if not isinstance(entry, dict):
            continue
        description = str(entry.get("description") or "").strip()
        if not description or len(description) > COMMENT_MAX_LENGTH:
            continue
        created_at = _parse_comment_timestamp(entry.get("created_at")) or utcnow()
        mind_map.comments.append(
            MapComment(description=description, created_at=created_at)
        )


def import_spec(payload: dict) -> MindMap:
    """Create a map from the radial mind map specification format.

    Expected shape::

        {"label": "Mi vida", "branches": [
            {"label": "...", "side": "left", "yOffset": -350, "color": "#84CC16",
             "children": [{"label": "...", "children": [...]}]}
        ]}

    Every node inherits the colour of its main branch, which is what the
    connectors and the junction circles are painted with.

    A node may also carry its task metadata: ``type``, ``checked``,
    ``frequency``, ``metric``, ``selected``, ``note``, ``url``, ``image``,
    ``attachment``, ``dueDate``, ``fontSize``, ``fontWeight``, ``relationTo``
    and ``relationLabel`` (the snake_case spelling is accepted as well).
    Unknown keys are ignored.
    """
    label = str(payload.get("label") or "Untitled map")
    branches = payload.get("branches") or []
    if not isinstance(branches, list):
        raise ServiceError("branches must be a list")

    mind_map = MindMap(title=label)
    db.session.add(mind_map)
    db.session.flush()
    root = Node(
        map_id=mind_map.id,
        text=label,
        color=DEFAULT_EDGE_COLOR,
        text_color=DEFAULT_TEXT_COLOR,
        edge_color=DEFAULT_EDGE_COLOR,
        sort_order=0,
    )
    mind_map.nodes.append(root)
    db.session.flush()

    for index, branch in enumerate(branches):
        if not isinstance(branch, dict):
            raise ServiceError("every branch must be an object")
        _import_branch(mind_map, root, branch, index)

    db.session.commit()
    pin_every_node(mind_map)
    return mind_map


def pin_every_node(mind_map: MindMap) -> None:
    """Freeze the arrangement of a map: from now on the user places the nodes.

    The automatic layout decides where every node sits for the first time,
    and then each node is pinned: nothing moves on its own any more.
    """
    positions = layout_for_map(mind_map)
    changed = False
    for node in mind_map.nodes:
        position = positions.get(node.id)
        if position and (node.pos_x, node.pos_y, node.pinned) != (position[0], position[1], True):
            node.pos_x = position[0]
            node.pos_y = position[1]
            node.pinned = True
            changed = True
    if changed:
        db.session.commit()


def seed_mi_vida_if_empty() -> int | None:
    """Import the bundled ``Mi vida`` map when the database has no maps.

    Returns the id of the new map, or ``None`` when nothing was seeded: a
    database that already holds a map is left untouched.
    """
    if db.session.scalars(select(MindMap).limit(1)).first() is not None:
        return None
    if not MI_VIDA_FILE.exists():
        return None
    payload = json.loads(MI_VIDA_FILE.read_text(encoding="utf-8"))
    mind_map = import_spec(payload)
    return mind_map.id


def _import_branch(mind_map: MindMap, parent: Node, data: dict, index: int) -> Node:
    side = _side_of(data, 1)
    color = str(data.get("color") or DEFAULT_EDGE_COLOR)
    node = Node(
        map_id=mind_map.id,
        text=str(data.get("label") or ""),
        color=color,
        text_color=DEFAULT_TEXT_COLOR,
        edge_color=color,
        side=side,
        y_offset=_offset_of(data),
        sort_order=index,
        **_spec_metadata_kwargs(data),
    )
    node.parent = parent
    mind_map.nodes.append(node)
    db.session.flush()
    for child_index, child in enumerate(data.get("children") or []):
        if not isinstance(child, dict):
            raise ServiceError("every child must be an object")
        _import_child(mind_map, node, child, color, child_index)
    return node


def _import_child(mind_map: MindMap, parent: Node, data: dict, color: str, index: int) -> Node:
    own_color = str(data.get("color") or color)
    node = Node(
        map_id=mind_map.id,
        text=str(data.get("label") or ""),
        color=own_color,
        text_color=DEFAULT_TEXT_COLOR,
        edge_color=own_color,
        side=_side_of(data, 0),
        y_offset=_offset_of(data),
        sort_order=index,
        **_spec_metadata_kwargs(data),
    )
    node.parent = parent
    mind_map.nodes.append(node)
    db.session.flush()
    for child_index, child in enumerate(data.get("children") or []):
        if not isinstance(child, dict):
            raise ServiceError("every child must be an object")
        _import_child(mind_map, node, child, color, child_index)
    return node


def _side_of(data: dict, default: int) -> int:
    """The side of a node: ``-1`` on the left, ``1`` on the right."""
    side = str(data.get("side", "")).strip().lower()
    if side == "left":
        return -1
    if side == "right":
        return 1
    return default


def _offset_of(data: dict) -> float:
    """The vertical offset of a node (``yOffset`` or ``y_offset``)."""
    for name in ("yOffset", "y_offset"):
        if name in data and data[name] is not None:
            return float(data[name] or 0.0)
    return 0.0


def _number(value, default: float = 0.0) -> float:
    """Read a number that may be missing or malformed.

    An export of another tool can carry anything: a number that cannot be
    read falls back to the default instead of breaking the whole import.
    """
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _side_number(value) -> int:
    """Read the side of a node: -1 on the left, 1 on the right, 0 when unset."""
    return int(_number(value))


def _build_node_tree(mind_map: MindMap, data: dict, parent: Node | None) -> Node:
    if not isinstance(data, dict):
        raise ServiceError("every node must be an object")
    children = data.get("children") or []
    if not isinstance(children, list):
        raise ServiceError("children must be a list")
    node = Node(
        map_id=mind_map.id,
        text=str(data.get("text") or "New idea"),
        color=str(data.get("color") or DEFAULT_NODE_COLOR),
        text_color=str(data.get("text_color") or DEFAULT_TEXT_COLOR),
        edge_color=str(data.get("edge_color") or DEFAULT_EDGE_COLOR),
        collapsed=bool(data.get("collapsed")),
        # The placement of the node: an imported map keeps the arrangement of
        # the exported one instead of being laid out again.
        pos_x=_number(data.get("pos_x")),
        pos_y=_number(data.get("pos_y")),
        pinned=bool(data.get("pinned")),
        side=_side_number(data.get("side")),
        y_offset=_number(data.get("y_offset")),
        sort_order=int(data.get("sort_order") or 0),
    )
    # The task metadata travels with the tree: an undo must not wipe the due
    # date, the metric or the note of a node.
    _apply_metadata(node, data)
    node.parent = parent
    mind_map.nodes.append(node)
    for index, child in enumerate(data.get("children", []) or []):
        child_node = _build_node_tree(mind_map, child, node)
        child_node.sort_order = index
    db.session.flush()
    if not data.get("color"):
        auto_fill, auto_line = auto_branch_colors(node.id or 1)
        node.color = auto_fill
        node.edge_color = str(data.get("edge_color") or auto_line)
    elif not data.get("edge_color"):
        node.edge_color = derive_edge_color(node.color)
    return node


def replace_map_tree(mind_map: MindMap, payload: dict) -> MindMap:
    """Replace the whole node tree of a map with the given nested payload."""
    title = str(payload.get("title") or "").strip()
    if title:
        mind_map.title = title

    depths = node_depths(mind_map)
    victims = sorted(mind_map.nodes, key=lambda n: depths.get(n.id, 0), reverse=True)
    for victim in victims:
        db.session.delete(victim)
    db.session.flush()

    root_data = payload.get("root")
    if root_data is not None and not isinstance(root_data, dict):
        raise ServiceError("root must be an object")
    if root_data:
        mind_map.nodes.append(_build_node_tree(mind_map, root_data, None))
    else:
        mind_map.nodes.append(
            Node(
                text="Central idea",
                color=DEFAULT_NODE_COLOR,
                text_color=DEFAULT_TEXT_COLOR,
                edge_color=DEFAULT_EDGE_COLOR,
                sort_order=0,
            )
        )
    db.session.commit()
    return mind_map
