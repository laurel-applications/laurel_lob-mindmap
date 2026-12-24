import pytest

from app.layout import bbox, build_tree, hidden_ids, layout_tree


def _node(node_id, parent=None, sort_order=0, pos=(0.0, 0.0), collapsed=False, pinned=False):
    return {
        "id": node_id,
        "parent_id": parent,
        "sort_order": sort_order,
        "pos_x": pos[0],
        "pos_y": pos[1],
        "pinned": pinned,
        "collapsed": collapsed,
    }


def test_single_root_is_placed_at_the_origin():
    positions = layout_tree([_node(1)])

    assert positions[1] == (0.0, 0.0)


def test_children_are_right_of_the_parent_and_centred():
    positions = layout_tree([_node(1), _node(2, 1), _node(3, 1)])

    assert positions[2][0] > positions[1][0]
    assert positions[3][0] > positions[1][0]
    assert positions[2][1] < positions[3][1]
    assert positions[1][1] == pytest.approx((positions[2][1] + positions[3][1]) / 2)


def test_depth_increases_with_every_level():
    positions = layout_tree([_node(1), _node(2, 1), _node(3, 2)])

    assert positions[3][0] > positions[2][0] > positions[1][0]


def test_manual_offsets_are_ignored_for_unpinned_nodes():
    positions = layout_tree([_node(1, pos=(10.0, -5.0))])

    assert positions[1] == (0.0, 0.0)


def test_pinned_nodes_keep_their_absolute_position():
    positions = layout_tree([_node(1, pos=(10.0, -5.0), pinned=True)])

    assert positions[1] == (10.0, -5.0)


def test_children_follow_a_pinned_parent():
    positions = layout_tree(
        [_node(1, pos=(100.0, 50.0), pinned=True), _node(2, 1)]
    )

    # The child keeps its relative offset from the parent.
    assert positions[2][0] > positions[1][0]
    assert positions[2][1] == pytest.approx(positions[1][1])


def test_a_pinned_child_does_not_follow_its_parent():
    pinned_child = layout_tree(
        [_node(1, pos=(100.0, 50.0), pinned=True), _node(2, 1, pos=(7.0, 9.0), pinned=True)]
    )

    assert pinned_child[2] == (7.0, 9.0)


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


def test_multiple_roots_are_stacked_vertically():
    positions = layout_tree([_node(1), _node(2)])

    assert positions[1][1] != positions[2][1]


def test_build_tree_groups_children_and_roots():
    by_id, children, roots = build_tree([_node(1), _node(2, 1), _node(3, 1)])

    assert set(by_id) == {1, 2, 3}
    assert [n["id"] for n in roots] == [1]
    assert [n["id"] for n in children[1]] == [2, 3]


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


def test_layout_accepts_orm_objects(sample_map):
    from app import services

    positions = layout_tree(services.get_map(sample_map.id).nodes)

    assert len(positions) == 3
    assert all(isinstance(x, float) for x, _ in positions.values())
