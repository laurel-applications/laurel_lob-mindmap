"""Pure-Python mind map layout: balanced, free placement, two-sided.

The shape is the classic mind map: the central topic sits in the middle and
its branches spread to **both** sides, balanced by how heavy each branch is.
Every branch remembers the side it belongs to, so moving a branch to the left
keeps it there instead of snapping back.

Two coordinate systems live here:

* the **relative** layout, where every child sits at a fixed offset from its
  parent (to the right or to the left, depending on the branch);
* the **absolute** resolution, where a node the user dragged (``pinned``)
  keeps the exact position it was dropped on and everything else follows its
  parent.
"""

from __future__ import annotations

from collections import defaultdict

NODE_WIDTH = 180.0
NODE_HEIGHT = 56.0
H_GAP = 90.0
V_GAP = 20.0

LEFT = -1
RIGHT = 1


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
                "side": int(get("side") or 0),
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


def _subtree_weight(node_id: int, children: dict, by_id: dict) -> int:
    """How many nodes hang below a node (used to balance the two sides)."""
    total = 1
    for kid in children.get(node_id, []):
        total += _subtree_weight(kid["id"], children, by_id)
    return total


def _block_height(kids, children, by_id, memo) -> float:
    if not kids:
        return 0.0
    total = sum(_measure(kid["id"], children, by_id, memo) for kid in kids)
    total += V_GAP * (len(kids) - 1)
    return total


def _place(node_id, x, top, children, by_id, memo, positions, direction) -> None:
    """Place a node and its subtree inside the relative tree frame."""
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
    step = direction * (NODE_WIDTH + H_GAP)
    for kid in kids:
        _place(kid["id"], x + step, child_top, children, by_id, memo, positions, direction)
        child_top += _measure(kid["id"], children, by_id, memo) + V_GAP


def assign_sides(kids, children, by_id, root) -> dict[int, int]:
    """Decide which side of the centre every branch belongs to.

    Priority: an explicit side (the user dragged the branch), then the lean of
    a pinned node, and finally automatic balancing by subtree weight.
    """
    sides: dict[int, int] = {}
    left_weight = 0
    right_weight = 0
    pending = []
    for kid in kids:
        side = int(kid.get("side") or 0)
        if side == 0 and kid["pinned"]:
            # Follow the way the branch leans.
            side = LEFT if kid["pos_x"] < root["pos_x"] else RIGHT
        if side == 0:
            pending.append(kid)
            continue
        sides[kid["id"]] = side
        weight = _subtree_weight(kid["id"], children, by_id)
        if side == LEFT:
            left_weight += weight
        else:
            right_weight += weight

    for kid in pending:
        weight = _subtree_weight(kid["id"], children, by_id)
        if right_weight <= left_weight:
            sides[kid["id"]] = RIGHT
            right_weight += weight
        else:
            sides[kid["id"]] = LEFT
            left_weight += weight
    return sides


def relative_layout(nodes) -> dict[int, tuple[float, float]]:
    """Balanced tree positions with the central topic in the middle."""
    by_id, children, roots = build_tree(nodes)
    if not by_id:
        return {}

    memo: dict[int, float] = {}
    positions: dict[int, tuple[float, float]] = {}
    root = roots[0]
    kids = children.get(root["id"], [])

    if kids:
        sides = assign_sides(kids, children, by_id, root)
        right = [kid for kid in kids if sides[kid["id"]] == RIGHT]
        left = [kid for kid in kids if sides[kid["id"]] == LEFT]
        right_block = _block_height(right, children, by_id, memo)
        left_block = _block_height(left, children, by_id, memo)
        total = max(right_block, left_block, NODE_HEIGHT)

        top = -total / 2.0
        for kid in right:
            _measure(kid["id"], children, by_id, memo)
            _place(kid["id"], NODE_WIDTH + H_GAP, top, children, by_id, memo, positions, RIGHT)
            top += _measure(kid["id"], children, by_id, memo) + V_GAP

        top = -total / 2.0
        for kid in left:
            _measure(kid["id"], children, by_id, memo)
            _place(kid["id"], -(NODE_WIDTH + H_GAP), top, children, by_id, memo, positions, LEFT)
            top += _measure(kid["id"], children, by_id, memo) + V_GAP
    else:
        total = NODE_HEIGHT

    positions[root["id"]] = (0.0, 0.0)

    # Any extra root is parked to the right of the centre.
    extra_top = -total / 2.0
    for extra in roots[1:]:
        _measure(extra["id"], children, by_id, memo)
        _place(extra["id"], NODE_WIDTH + H_GAP, extra_top, children, by_id, memo, positions, RIGHT)
        extra_top += _measure(extra["id"], children, by_id, memo) + V_GAP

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
