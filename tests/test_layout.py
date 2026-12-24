import pytest

from app.layout import (
    H_GAP,
    LEFT,
    NODE_HEIGHT,
    NODE_WIDTH,
    RIGHT,
    assign_sides,
    bbox,
    build_tree,
    hidden_ids,
    layout_tree,
)


def _node(node_id, parent=None, sort_order=0, pos=(0.0, 0.0), collapsed=False, pinned=False, side=0):
    return {
        "id": node_id,
        "parent_id": parent,
        "sort_order": sort_order,
        "pos_x": pos[0],
        "pos_y": pos[1],
        "pinned": pinned,
        "side": side,
        "collapsed": collapsed,
    }


def test_single_root_is_placed_at_the_origin():
    positions = layout_tree([_node(1)])

    assert positions[1] == (0.0, 0.0)


def test_branches_spread_to_both_sides():
    positions = layout_tree([_node(1), _node(2, 1), _node(3, 1)])

    left = [n for n in (2, 3) if positions[n][0] < 0]
    right = [n for n in (2, 3) if positions[n][0] > 0]

    assert len(left) == 1
    assert len(right) == 1


def test_branches_are_balanced_by_weight():
    # A heavy branch and two light ones: the heavy one does not share a side
    # with both of them.
    nodes = [_node(1), _node(2, 1), _node(3, 1), _node(4, 1)]
    nodes += [_node(5, 2), _node(6, 2), _node(7, 2)]

    positions = layout_tree(nodes)

    heavy = positions[2][0]
    others = [positions[3][0], positions[4][0]]

    assert (heavy < 0) != all(o < 0 for o in others)


def test_an_explicit_side_is_respected():
    positions = layout_tree([_node(1), _node(2, 1, side=LEFT), _node(3, 1, side=RIGHT)])

    assert positions[2][0] < 0
    assert positions[3][0] > 0


def test_a_pinned_branch_follows_its_lean():
    positions = layout_tree(
        [_node(1), _node(2, 1, pos=(-400.0, 0.0), pinned=True), _node(3, 1)]
    )

    # The pinned branch keeps its spot and the other one balances the map.
    assert positions[2] == (-400.0, 0.0)
    assert positions[3][0] > 0


def test_the_left_side_is_mirrored():
    positions = layout_tree([_node(1), _node(2, 1, side=LEFT), _node(3, 2)])

    assert positions[2][0] == -(NODE_WIDTH + H_GAP)
    assert positions[3][0] < positions[2][0]


def test_depth_grows_outward():
    positions = layout_tree([_node(1), _node(2, 1, side=RIGHT), _node(3, 2)])

    assert positions[3][0] > positions[2][0] > 0


def test_siblings_are_stacked_vertically():
    positions = layout_tree([_node(1), _node(2, 1, side=RIGHT), _node(3, 1, side=RIGHT)])

    assert positions[2][1] != positions[3][1]
    assert positions[2][0] == positions[3][0]


def test_pinned_nodes_keep_their_absolute_position():
    positions = layout_tree([_node(1, pos=(10.0, -5.0), pinned=True)])

    assert positions[1] == (10.0, -5.0)


def test_offsets_are_ignored_for_unpinned_nodes():
    positions = layout_tree([_node(1, pos=(10.0, -5.0))])

    assert positions[1] == (0.0, 0.0)


def test_children_follow_a_pinned_parent():
    positions = layout_tree(
        [_node(1, pos=(100.0, 50.0), pinned=True), _node(2, 1)]
    )

    assert positions[2][0] > positions[1][0]
    assert positions[2][1] == pytest.approx(positions[1][1])


def test_a_pinned_child_does_not_follow_its_parent():
    positions = layout_tree(
        [_node(1, pos=(100.0, 50.0), pinned=True), _node(2, 1, pos=(7.0, 9.0), pinned=True)]
    )

    assert positions[2] == (7.0, 9.0)


def test_collapsed_node_hides_its_subtree():
    positions = layout_tree([_node(1, collapsed=True), _node(2, 1), _node(3, 2)])

    assert 1 in positions
    assert 2 not in positions
    assert 3 not in positions


def test_collapsed_subtree_can_still_be_laid_out():
    positions = layout_tree(
        [_node(1, collapsed=True), _node(2, 1)], respect_collapsed=False
    )

    assert 2 in positions


def test_empty_input_returns_no_positions():
    assert layout_tree([]) == {}


def test_nodes_with_a_missing_parent_become_roots():
    positions = layout_tree([_node(1), _node(2, 99)])

    assert set(positions) == {1, 2}


def test_extra_roots_are_parked_to_the_right():
    positions = layout_tree([_node(1), _node(2)])

    assert positions[1] == (0.0, 0.0)
    assert positions[2][0] > 0


def test_children_are_sorted_by_sort_order():
    _, children, _ = build_tree(
        [_node(1), _node(2, 1, sort_order=5), _node(3, 1, sort_order=1)]
    )

    assert [n["id"] for n in children[1]] == [3, 2]


def test_hidden_ids_collects_descendants_of_collapsed_nodes():
    by_id, children, _ = build_tree([_node(1, collapsed=True), _node(2, 1), _node(3, 2)])

    assert hidden_ids(by_id, children) == {2, 3}


def test_bbox_covers_every_position():
    positions = layout_tree([_node(1), _node(2, 1)])

    min_x, min_y, max_x, max_y = bbox(positions)

    assert min_x <= positions[1][0]
    assert min_y <= positions[1][1]
    assert max_x > min_x
    assert max_y > min_y


def test_bbox_of_empty_positions_is_zero():
    assert bbox({}) == (0.0, 0.0, 0.0, 0.0)


def test_assign_sides_balances_without_explicit_choices():
    by_id, children, roots = build_tree([_node(1), _node(2, 1), _node(3, 1), _node(4, 1)])

    sides = assign_sides(children[1], children, by_id, roots[0])

    assert set(sides.values()) == {LEFT, RIGHT}
    assert sorted(sides.values()).count(RIGHT) == 2


def test_assign_sides_keeps_an_explicit_choice():
    by_id, children, roots = build_tree(
        [_node(1), _node(2, 1, side=LEFT), _node(3, 1), _node(4, 1)]
    )

    sides = assign_sides(children[1], children, by_id, roots[0])

    assert sides[2] == LEFT
    assert sides[3] == RIGHT
    assert sides[4] == RIGHT


def test_layout_accepts_orm_objects(sample_map):
    from app import services

    positions = layout_tree(services.get_map(sample_map.id).nodes)

    assert len(positions) == 3
    assert all(isinstance(x, float) for x, _ in positions.values())
    assert NODE_HEIGHT > 0
