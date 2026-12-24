"""Pure-Python tree layout with free placement.

Two coordinate systems live here:

* the **relative** layout, a tidy tree where every child sits at a fixed
  offset from its parent;
* the **absolute** resolution, where a node the user dragged (``pinned``)
  keeps the exact position it was dropped on, and every other node follows
  its parent.

That is what makes "move the nodes wherever I want" work without losing the
automatic arrangement for new nodes.
"""

from __future__ import annotations

from collections import defaultdict

NODE_WIDTH = 180.0
NODE_HEIGHT = 56.0
H_GAP = 90.0
V_GAP = 20.0


def _normalise(nodes) -> list[dict]:
    """Convert model-like objects or dicts into a plain, hashable structure."""
    out: list[dict] = []
    for raw in nodes:
        if isinstance(raw, dict):
            get = raw.get
        else:  # SQLAlchemy model
            def get(key, default=None):
                return getattr(raw, key, default)
        parent_id = get("parent_id")
        out.append(
            {
                "id": int(get("id")),
                "parent_id": int(parent_id) if parent_id is not None else None,
                "sort_order": int(get("sort_order") or 0),
                "pos_x": float(get("pos_x") or 0.0),
                "pos_y": float(get("pos_y") or 0.0),
                "pinned": bool(get("pinned")),
                "collapsed": bool(get("collapsed")),
            }
        )
    return out


def build_tree(nodes):
    """Return ``(by_id, children, roots)`` for a flat node collection."""
    normalised = _normalise(nodes)
    by_id = {n["id"]: n for n in normalised}
    children: dict[int, list[dict]] = defaultdict(list)
    roots: list[dict] = []
    for node in normalised:
        parent_id = node["parent_id"]
        if parent_id is None or parent_id not in by_id:
            roots.append(node)
        else:
            children[parent_id].append(node)
    for bucket in children.values():
        bucket.sort(key=lambda n: (n["sort_order"], n["id"]))
    roots.sort(key=lambda n: (n["sort_order"], n["id"]))
    return by_id, dict(children), roots


def _measure(node_id: int, children: dict, by_id: dict, memo: dict) -> float:
    """Height of the block occupied by a node and its subtree."""
    if node_id in memo:
        return memo[node_id]
    kids = children.get(node_id, [])
    if not kids:
        memo[node_id] = NODE_HEIGHT
        return NODE_HEIGHT
    total = sum(_measure(kid["id"], children, by_id, memo) for kid in kids)
    total += V_GAP * (len(kids) - 1)
    memo[node_id] = max(NODE_HEIGHT, total)
    return memo[node_id]


def _place(node_id, x, top, children, by_id, memo, positions) -> None:
    """Place a node and its subtree in the relative tree frame."""
    node = by_id[node_id]
    # A node is centred on the block it occupies: for a leaf that is its own
    # height, for an inner node the whole subtree block.
    positions[node_id] = (x, top + memo[node_id] / 2.0)
    kids = children.get(node_id, [])
    if not kids:
        return
    kids_total = sum(_measure(kid["id"], children, by_id, memo) for kid in kids)
    kids_total += V_GAP * (len(kids) - 1)
    child_top = top + (memo[node_id] - kids_total) / 2.0
    for kid in kids:
        _place(kid["id"], x + NODE_WIDTH + H_GAP, child_top, children, by_id, memo, positions)
        child_top += _measure(kid["id"], children, by_id, memo) + V_GAP


def relative_layout(nodes) -> dict[int, tuple[float, float]]:
    """Tidy tree positions, anchored with the first root at the origin."""
    by_id, children, roots = build_tree(nodes)
    if not by_id:
        return {}
    memo: dict[int, float] = {}
    positions: dict[int, tuple[float, float]] = {}
    top = 0.0
    for root in roots:
        height = _measure(root["id"], children, by_id, memo)
        _place(root["id"], 0.0, top, children, by_id, memo, positions)
        top += height + V_GAP
    if roots:
        anchor = positions[roots[0]["id"]]
        shift_x, shift_y = -anchor[0], -anchor[1]
        for node_id in positions:
            x, y = positions[node_id]
            positions[node_id] = (x + shift_x, y + shift_y)
    return positions


def hidden_ids(by_id: dict, children: dict) -> set[int]:
    """Ids of every node hidden behind a collapsed ancestor."""
    hidden: set[int] = set()

    def mark(node_id: int) -> None:
        for child in children.get(node_id, []):
            hidden.add(child["id"])
            mark(child["id"])

    for node_id, node in by_id.items():
        if node["collapsed"]:
            mark(node_id)
    return hidden


def layout_tree(nodes, respect_collapsed: bool = True) -> dict[int, tuple[float, float]]:
    """Compute the on-screen position of every node.

    Pinned nodes keep the absolute position they were dropped on. Every other
    node follows its parent, so dragging a branch carries its whole subtree.
    """
    by_id, children, roots = build_tree(nodes)
    if not by_id:
        return {}

    relative = relative_layout(nodes)

    # Offset of every node relative to its parent in the tree frame.
    offsets: dict[int, tuple[float, float]] = {}
    for node_id, node in by_id.items():
        parent_id = node["parent_id"]
        if parent_id in relative and parent_id in by_id:
            px, py = relative[parent_id]
            cx, cy = relative[node_id]
            offsets[node_id] = (cx - px, cy - py)

    absolute: dict[int, tuple[float, float]] = {}

    def resolve(node_id: int, parent_pos) -> None:
        node = by_id[node_id]
        if node["pinned"]:
            position = (node["pos_x"], node["pos_y"])
        elif parent_pos is None:
            position = relative[node_id]
        else:
            offset = offsets.get(node_id, (0.0, 0.0))
            position = (parent_pos[0] + offset[0], parent_pos[1] + offset[1])
        absolute[node_id] = position
        for child in children.get(node_id, []):
            resolve(child["id"], position)

    for root in roots:
        resolve(root["id"], None)

    if respect_collapsed:
        for hidden in hidden_ids(by_id, children):
            absolute.pop(hidden, None)

    return absolute


def bbox(positions: dict[int, tuple[float, float]]) -> tuple[float, float, float, float]:
    """Bounding box ``(min_x, min_y, max_x, max_y)`` of the given positions."""
    if not positions:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    return (min(xs), min(ys), max(xs) + NODE_WIDTH, max(ys) + NODE_HEIGHT)
