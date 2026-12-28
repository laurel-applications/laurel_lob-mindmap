"""UI tests: the editor driven in a real browser.

These cover what the Python unit tests cannot see: the drawing, the gestures
and the round trip from the browser to the database.
"""

from __future__ import annotations

import json
import pathlib
import urllib.request

import pytest

from tests.ui.conftest import api, node_boxes, overlaps


def _status(page, live_server, path):
    with urllib.request.urlopen(live_server + path) as response:
        return response.status, json.loads(response.read().decode())


def _transforms(editor):
    """The rendered position of every node, by its label."""
    return editor.evaluate(
        """() => {
             const out = {};
             document.querySelectorAll('#layer-nodes > g.node').forEach((g) => {
               const title = g.querySelector('title');
               out[title ? title.textContent : ''] = g.style.transform;
             });
             return out;
           }"""
    )


def _positions(editor):
    """The position of every node, by its label."""
    return editor.evaluate(
        """() => {
             const out = {};
             window.mindmap.state.nodes.forEach((node, id) => {
               const pos = window.mindmap.state.positions.get(id);
               out[node.text] = { x: pos.x, y: pos.y };
             });
             return out;
           }"""
    )


# --------------------------------------------------------------------------- #
# Drawing
# --------------------------------------------------------------------------- #
def test_the_editor_draws_the_tree(editor):
    assert editor.locator("#layer-nodes > g.node").count() == 4
    assert editor.locator("#layer-edges path.edge").count() == 3


def test_a_junction_circle_marks_every_split(editor):
    # Only a node that actually splits carries a circle: the central topic
    # and every leaf stay without one. The circle has to be a direct child of
    # the node: the round button and the tick box carry circles of their own.
    circles = editor.locator("#layer-nodes > g.node > circle:not([display])")
    assert circles.count() == 1

    with_circle = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-nodes > g.node'))
             .filter((g) => !g.querySelector('circle').hasAttribute('display'))
             .map((g) => g.querySelector('text').textContent)"""
    )
    assert with_circle == ["Branch A"]


def test_the_central_topic_is_bigger_and_bold(editor):
    sizes = editor.evaluate(
        """() => {
             const out = {};
             document.querySelectorAll('#layer-nodes > g.node').forEach((g) => {
               const t = g.querySelector('text');
               out[t.textContent] = {
                 size: parseFloat(t.getAttribute('font-size')),
                 weight: t.getAttribute('font-weight')
               };
             });
             return out;
           }"""
    )

    assert sizes["Central idea"]["size"] > sizes["Branch A"]["size"]
    assert sizes["Branch A"]["size"] > sizes["Leaf"]["size"]
    assert sizes["Central idea"]["weight"] == "700"


def test_the_connectors_use_the_branch_colour(editor):
    colours = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-edges path.edge'))
             .map((p) => p.getAttribute('stroke'))"""
    )
    assert all(colour and colour.startswith("#") for colour in colours)
    assert len(set(colours)) >= 2


def test_labels_never_overlap(editor):
    assert overlaps(node_boxes(editor)) == []


def test_a_branch_label_breaks_its_connector(editor):
    # The connector to a branch is drawn in two pieces: the line stops before
    # the label and resumes towards the junction circle.
    segments = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-edges path.edge'))
             .map((p) => (p.getAttribute('d').match(/M/g) || []).length)"""
    )
    assert 2 in segments


# --------------------------------------------------------------------------- #
# Gestures
# --------------------------------------------------------------------------- #
def test_dragging_a_node_moves_it_and_its_connectors(editor):
    before = editor.evaluate(
        """() => {
             const g = document.querySelector('#layer-nodes > g.node');
             const path = document.querySelector('#layer-edges path.edge');
             return { transform: g.style.transform, d: path.getAttribute('d') };
           }"""
    )

    node = editor.locator("#layer-nodes > g.node").first
    box = node.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 + 120, box["y"] + box["height"] / 2 + 40, steps=8)
    during = editor.evaluate(
        """() => {
             const g = document.querySelector('#layer-nodes > g.node');
             const path = document.querySelector('#layer-edges path.edge');
             return { transform: g.style.transform, d: path.getAttribute('d') };
           }"""
    )
    editor.mouse.up()

    assert during["transform"] != before["transform"]
    assert during["d"] != before["d"]


def _screen_boxes(editor, labels):
    return editor.evaluate(
        """(wanted) => {
             const out = {};
             window.mindmap.state.nodes.forEach((node, id) => {
               if (wanted.indexOf(node.text) === -1) { return; }
               const g = document.querySelector('#layer-nodes > g.node[data-id="' + id + '"]');
               const r = g.getBoundingClientRect();
               out[node.text] = { left: r.left, right: r.right, top: r.top, bottom: r.bottom };
             });
             return out;
           }""",
        labels,
    )


def _box_covering(boxes, labels, padding=14):
    picked = [boxes[label] for label in labels]
    return {
        "left": min(box["left"] for box in picked) - padding,
        "top": min(box["top"] for box in picked) - padding,
        "right": max(box["right"] for box in picked) + padding,
        "bottom": max(box["bottom"] for box in picked) + padding,
    }


def test_a_box_selection_moves_every_selected_node_together(editor, live_server, simple_map):
    # Two nodes of the same branch on one side of the map: Branch A and Leaf.
    boxes = _screen_boxes(editor, ["Branch A", "Leaf", "Branch B"])
    box = _box_covering(boxes, ["Branch A", "Leaf"])

    editor.click("#btn-box-select")
    assert editor.locator("#btn-box-select").get_attribute("aria-pressed") == "true"

    editor.mouse.move(box["left"], box["top"])
    editor.mouse.down()
    editor.mouse.move(box["right"], box["bottom"], steps=8)
    assert editor.locator("#selection-box").is_visible()
    editor.mouse.up()
    editor.wait_for_timeout(300)

    selected = editor.evaluate(
        """() => Array.from(window.mindmap.state.selected)
             .map((id) => window.mindmap.state.nodes.get(id).text).sort()"""
    )
    assert selected == ["Branch A", "Leaf"]
    assert editor.locator("#selection-box").is_hidden()
    assert editor.locator("#layer-nodes > g.node > rect.selection:not([display])").count() == 2
    assert editor.locator("#node-toolbar").is_hidden()

    def positions():
        status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
        return {
            node["text"]: (node["pos_x"], node["pos_y"], node["pinned"])
            for node in payload["nodes"]
        }

    before = positions()
    branch = editor.locator("#layer-nodes > g.node", has_text="Branch A").first
    branch_box = branch.bounding_box()
    start_x = branch_box["x"] + branch_box["width"] / 2
    start_y = branch_box["y"] + branch_box["height"] / 2
    editor.mouse.move(start_x, start_y)
    editor.mouse.down()
    editor.mouse.move(start_x + 80, start_y + 40, steps=8)
    editor.mouse.up()
    editor.wait_for_timeout(800)

    after = positions()
    delta_a = (after["Branch A"][0] - before["Branch A"][0], after["Branch A"][1] - before["Branch A"][1])
    delta_leaf = (after["Leaf"][0] - before["Leaf"][0], after["Leaf"][1] - before["Leaf"][1])
    assert abs(delta_a[0]) > 1
    assert abs(delta_a[1]) > 1
    assert abs(delta_a[0] - delta_leaf[0]) < 0.01
    assert abs(delta_a[1] - delta_leaf[1]) < 0.01
    assert after["Branch A"][2] is True
    assert after["Leaf"][2] is True
    assert after["Branch B"] == before["Branch B"]
    assert after["Central idea"] == before["Central idea"]
    assert editor.locator("#layer-nodes > g.node > rect.selection:not([display])").count() == 2
    assert editor.locator("#node-toolbar").is_hidden()


def test_shift_dragging_on_the_empty_canvas_also_selects_with_a_box(editor):
    boxes = _screen_boxes(editor, ["Branch A", "Leaf"])
    box = _box_covering(boxes, ["Branch A", "Leaf"])

    editor.keyboard.down("Shift")
    editor.mouse.move(box["left"], box["top"])
    editor.mouse.down()
    editor.mouse.move(box["right"], box["bottom"], steps=8)
    editor.mouse.up()
    editor.keyboard.up("Shift")
    editor.wait_for_timeout(300)

    selected = editor.evaluate(
        """() => Array.from(window.mindmap.state.selected)
             .map((id) => window.mindmap.state.nodes.get(id).text).sort()"""
    )
    assert selected == ["Branch A", "Leaf"]


def test_the_connectors_follow_a_node_in_real_time(editor):
    def edges():
        return editor.evaluate(
            """() => {
                 const st = window.mindmap.state;
                 let branch = null;
                 let leaf = null;
                 st.nodes.forEach((node) => {
                   if (node.text === 'Branch A') { branch = node; }
                   if (node.text === 'Leaf') { leaf = node; }
                 });
                 return {
                   incoming: st.edges.get(branch.id).getAttribute('d'),
                   outgoing: st.edges.get(leaf.id).getAttribute('d'),
                 };
               }"""
        )

    before = edges()
    branch = editor.locator("#layer-nodes > g.node", has_text="Branch A").first
    box = branch.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 + 80, box["y"] + box["height"] / 2 + 35, steps=8)
    during = edges()
    editor.mouse.up()

    assert during["incoming"] != before["incoming"]
    assert during["outgoing"] != before["outgoing"]


def test_a_relation_line_follows_a_moved_target_in_real_time(editor, live_server, simple_map):
    ids = editor.evaluate(
        """() => {
             const out = {};
             window.mindmap.state.nodes.forEach((node) => {
               if (node.text === 'Branch A') { out.a = node.id; }
               if (node.text === 'Branch B') { out.b = node.id; }
             });
             return out;
           }"""
    )
    status, _ = api(
        live_server,
        "PATCH",
        "/api/nodes/%d" % ids["a"],
        {"relation_to": ids["b"]},
    )
    assert status == 200

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    before = editor.evaluate(
        "(id) => window.mindmap.state.relations.get(id).getAttribute('d')", ids["a"]
    )
    target = editor.locator("#layer-nodes > g.node", has_text="Branch B").first
    box = target.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 + 70, box["y"] + box["height"] / 2 + 30, steps=8)
    during = editor.evaluate(
        "(id) => window.mindmap.state.relations.get(id).getAttribute('d')", ids["a"]
    )
    editor.mouse.up()

    assert during != before


def test_a_dragged_node_is_pinned_and_survives_a_reload(editor, live_server, simple_map):
    # A leaf is a deeper node: dragging it pins it in place.
    node = editor.locator("#layer-nodes > g.node", has_text="Leaf").first
    box = node.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 - 90, box["y"] + box["height"] / 2 + 25, steps=8)
    editor.mouse.up()
    editor.wait_for_timeout(700)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    assert any(node["pinned"] for node in payload["nodes"])

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert editor.evaluate(
        "() => Array.from(window.mindmap.state.nodes.values()).some((n) => n.pinned)"
    )


def test_adding_a_child_shows_up_right_away(editor):
    editor.click("#btn-child")
    editor.wait_for_timeout(400)

    assert editor.locator("#layer-nodes > g.node").count() == 5


def test_deleting_a_branch_removes_its_children(editor):
    editor.locator("#layer-nodes > g.node").nth(1).click()
    editor.on("dialog", lambda dialog: dialog.accept())
    editor.click("#btn-delete")
    editor.wait_for_timeout(700)

    assert editor.locator("#layer-nodes > g.node").count() == 2


def test_double_clicking_renames_a_node(editor, live_server, simple_map):
    node = editor.locator("#layer-nodes > g.node").nth(1)
    node.dblclick()
    editor.wait_for_selector("#node-editor:not([hidden])")
    editor.fill("#node-editor", "Renamed branch")
    editor.press("#node-editor", "Enter")
    editor.wait_for_timeout(700)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert any(node["text"] == "Renamed branch" for node in payload["nodes"])


def test_the_inline_editor_sits_exactly_over_the_node_label(editor):
    node = editor.locator("#layer-nodes > g.node").nth(1)
    node.dblclick()
    editor.wait_for_selector("#node-editor:not([hidden])")

    geometry = editor.evaluate(
        """() => {
             const input = document.getElementById('node-editor');
             const box = input.getBoundingClientRect();
             const label = document.querySelector(
               '#layer-nodes > g.node text[style*="visibility: hidden"]'
             ).getBoundingClientRect();
             const group = document.querySelector(
               '#layer-nodes > g.node text[style*="visibility: hidden"]'
             ).closest('g.node');
             const info = window.mindmap.state.info.get(Number(group.getAttribute('data-id')));
             return {
               anchor: info.anchor,
               inputLeft: box.left, inputRight: box.right, inputTop: box.top,
               inputCenter: box.left + box.width / 2,
               labelLeft: label.left, labelRight: label.right, labelTop: label.top,
               labelCenter: label.left + label.width / 2,
             };
           }"""
    )

    assert abs(geometry["inputTop"] - geometry["labelTop"]) <= 2
    if geometry["anchor"] == "end":
        assert abs(geometry["inputRight"] - geometry["labelRight"]) <= 2
    elif geometry["anchor"] == "middle":
        assert abs(geometry["inputCenter"] - geometry["labelCenter"]) <= 2
    else:
        assert abs(geometry["inputLeft"] - geometry["labelLeft"]) <= 2


def test_the_selected_outline_keeps_its_size_while_editing(editor, live_server, simple_map):
    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [item for item in payload["nodes"] if item["text"] == "Leaf"][0]
    # A leaf is regular weight until it is selected: a long label makes the
    # change to bold visible in the measured width.
    api(live_server, "PATCH", "/api/nodes/%d" % leaf["id"],
        {"text": "Leaf with a long label for selection"})
    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")

    node_id = leaf["id"]
    node = editor.locator('#layer-nodes > g.node[data-id="%s"]' % node_id)
    node.click()
    editor.wait_for_timeout(300)

    def outline():
        return editor.evaluate(
            """(id) => {
                 const group = document.querySelector(
                   '#layer-nodes > g.node[data-id="' + id + '"]'
                 );
                 const box = group.querySelector('rect.selection').getBoundingClientRect();
                 return { left: box.left, top: box.top, width: box.width, height: box.height };
               }""",
            node_id,
        )

    clicked = outline()
    node.dblclick()
    editor.wait_for_selector("#node-editor:not([hidden])")
    editor.wait_for_timeout(150)
    editing = outline()

    for key in ("left", "top", "width", "height"):
        assert abs(editing[key] - clicked[key]) <= 0.5


def test_moving_a_branch_across_the_centre_switches_its_side(editor, live_server, simple_map):
    # The branch is dragged past the central topic, so it has to land on the
    # other half of the canvas.
    branch = editor.locator("#layer-nodes > g.node").nth(1)
    box = branch.bounding_box()
    centre = editor.evaluate(
        """() => {
             const st = window.mindmap.state;
             const rootId = Array.from(st.nodes.values()).find((n) => n.parent_id === null).id;
             const svg = document.getElementById('canvas').getBoundingClientRect();
             const pos = st.positions.get(rootId);
             return svg.left + pos.x * st.viewport.z + st.viewport.x;
           }"""
    )
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(centre - 90, box["y"] + box["height"] / 2, steps=12)
    editor.mouse.up()
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    moved = [node for node in payload["nodes"] if node["parent_id"] is not None]
    assert -1 in [node["side"] for node in moved]
    # The branch stays pinned where it was dropped; the layout does not snap
    # it back to an automatic spot.
    assert any(node["side"] == -1 and node["pinned"] is True for node in moved)


# --------------------------------------------------------------------------- #
# Chrome of the application
# --------------------------------------------------------------------------- #
def test_the_theme_toggle_switches_to_dark(editor):
    assert editor.evaluate("() => document.documentElement.getAttribute('data-theme')") is None

    editor.click("#btn-theme")
    editor.wait_for_timeout(300)

    assert editor.evaluate("() => document.documentElement.getAttribute('data-theme')") == "dark"
    assert editor.evaluate("() => localStorage.getItem('mindmap-theme')") == "dark"
    assert editor.evaluate(
        "() => getComputedStyle(document.body).backgroundColor"
    ) == "rgb(11, 18, 32)"


def test_the_theme_is_kept_after_a_reload(editor):
    editor.click("#btn-theme")
    editor.wait_for_timeout(200)
    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")

    assert editor.evaluate("() => document.documentElement.getAttribute('data-theme')") == "dark"

    # Switching back to light is stored too.
    editor.click("#btn-theme")
    editor.wait_for_timeout(200)
    assert editor.evaluate("() => localStorage.getItem('mindmap-theme')") == "light"
    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert editor.evaluate("() => document.documentElement.getAttribute('data-theme')") != "dark"
    assert editor.evaluate("() => localStorage.getItem('mindmap-theme')") == "light"
    assert editor.locator("#btn-theme").text_content() == "Dark"


def test_the_grid_mode_is_kept_in_local_storage_after_a_reload(editor):
    def grid_on():
        return editor.evaluate(
            "() => document.getElementById('canvas').classList.contains('grid')"
        )

    assert grid_on() is False
    editor.click("#btn-grid")
    editor.wait_for_timeout(200)
    assert grid_on() is True
    assert editor.evaluate("() => localStorage.getItem('mindmap-grid')") == "on"
    assert editor.locator("#btn-grid").get_attribute("aria-pressed") == "true"

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert grid_on() is True
    assert editor.evaluate("() => localStorage.getItem('mindmap-grid')") == "on"
    assert editor.locator("#btn-grid").get_attribute("aria-pressed") == "true"

    editor.click("#btn-grid")
    editor.wait_for_timeout(200)
    assert grid_on() is False
    assert editor.evaluate("() => localStorage.getItem('mindmap-grid')") == "off"

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert grid_on() is False
    assert editor.locator("#btn-grid").get_attribute("aria-pressed") == "false"


def test_the_arrangement_is_manual_and_only_the_dragged_node_moves(editor, live_server, simple_map):
    # The arrangement is done by hand: a node stays exactly where it was
    # dropped and nothing else moves on its own.
    assert editor.locator("#btn-arrange").count() == 0

    def positions():
        status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
        return {node["text"]: (node["pos_x"], node["pos_y"]) for node in payload["nodes"]}

    before = positions()

    node = editor.locator("#layer-nodes > g.node", has_text="Branch B").first
    box = node.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 + 90, box["y"] + box["height"] / 2 + 40, steps=8)
    editor.mouse.up()
    editor.wait_for_timeout(800)

    after = positions()
    assert after["Branch B"] != before["Branch B"]
    # The rest of the map did not move.
    assert after["Branch A"] == before["Branch A"]
    assert after["Leaf"] == before["Leaf"]
    assert after["Central idea"] == before["Central idea"]


def test_a_new_node_is_placed_next_to_its_parent_and_stays_there(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    editor.click("#btn-child")
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    children = [node for node in payload["nodes"] if node["text"] == "New idea"]
    assert children
    # The new node is pinned: it will not move on its own any more.
    assert children[0]["pinned"] is True


def test_adding_a_child_keeps_the_other_nodes_where_they_are(editor, live_server, simple_map):
    before = _transforms(editor)

    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)
    editor.click("#btn-child")
    editor.wait_for_timeout(900)

    after = _transforms(editor)
    # The rest of the map did not move on the screen.
    for label in ("Central idea", "Branch A", "Branch B", "Leaf"):
        assert after[label] == before[label]
    assert "New idea" in after


def test_a_new_child_lands_on_the_side_of_its_branch(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)
    editor.click("#btn-child")
    editor.wait_for_timeout(900)

    positions = _positions(editor)
    # The branch sits on the right of the central topic: the child follows.
    assert positions["New idea"]["x"] > positions["Branch A"]["x"]
    assert positions["New idea"]["x"] == pytest.approx(positions["Branch A"]["x"] + 300)
    # And it lands under the children the parent already has: "Branch A"
    # already carries the leaf, so the new node is two steps below it.
    assert positions["New idea"]["y"] == pytest.approx(positions["Branch A"]["y"] + 88)
    assert positions["New idea"]["y"] > positions["Leaf"]["y"]


def test_a_new_child_of_a_left_branch_lands_on_the_left(editor, live_server, simple_map):
    # "Branch B" sits on the left of the central topic.
    editor.locator("#layer-nodes > g.node", has_text="Branch B").first.click()
    editor.wait_for_timeout(300)
    editor.click("#btn-child")
    editor.wait_for_timeout(900)

    positions = _positions(editor)
    assert positions["Branch B"]["x"] < positions["Central idea"]["x"]
    assert positions["New idea"]["x"] < positions["Branch B"]["x"]
    assert positions["New idea"]["x"] == pytest.approx(positions["Branch B"]["x"] - 300)


def test_the_new_node_does_not_jump_when_the_server_answers(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    # The optimistic place, read in the same task as the click: the answer of
    # the server cannot have arrived yet.
    optimistic = editor.evaluate(
        """() => {
             document.getElementById('btn-child').click();
             const st = window.mindmap.state;
             let out = null;
             st.nodes.forEach((node, id) => {
               if (node.text === 'New idea') { out = st.positions.get(id); }
             });
             return out;
           }"""
    )
    assert optimistic is not None

    editor.wait_for_timeout(900)
    final = editor.evaluate(
        """() => {
             const st = window.mindmap.state;
             let out = null;
             st.nodes.forEach((node, id) => {
               if (node.text === 'New idea') { out = st.positions.get(id); }
             });
             return out;
           }"""
    )
    # The server places the node exactly where the browser did.
    assert (final["x"], final["y"]) == (optimistic["x"], optimistic["y"])


def test_the_toolbar_is_on_the_right(editor):
    assert editor.evaluate(
        """() => {
             const toolbar = document.getElementById('toolbar').getBoundingClientRect();
             const canvas = document.getElementById('canvas-wrap').getBoundingClientRect();
             return toolbar.left > canvas.left;
           }"""
    )


def test_the_opml_export_contains_the_labels(editor, live_server, simple_map):
    with urllib.request.urlopen(live_server + "/api/maps/%d/export.opml" % simple_map) as response:
        body = response.read().decode()
    assert "<opml" in body
    assert "Branch A" in body
    assert "Leaf" in body


def test_the_map_index_lists_the_map(editor, live_server, simple_map):
    editor.goto(live_server + "/")
    editor.wait_for_selector(".map-list")
    assert "UI map" in editor.locator(".map-list").inner_text()


# --------------------------------------------------------------------------- #
# The floating toolbar of the active node
# --------------------------------------------------------------------------- #
def test_the_nine_actions_of_the_toolbar_keep_the_order_of_the_spec(editor):
    actions = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#node-toolbar button[data-action]'))
             .map((b) => b.getAttribute('data-action'))"""
    )
    assert actions == [
        "ai", "style", "text", "image", "attach",
        "link", "relation", "comment", "more",
    ]


def test_the_toolbar_appears_over_the_selected_node_and_hides_again(editor):
    assert editor.locator("#node-toolbar").is_hidden()

    node = editor.locator("#layer-nodes > g.node", has_text="Branch A").first
    node.click()
    editor.wait_for_timeout(300)

    toolbar = editor.locator("#node-toolbar")
    assert toolbar.is_visible()

    # The toolbar sits over the node, not far away in a corner.
    node_box = node.bounding_box()
    bar_box = toolbar.bounding_box()
    node_centre = node_box["x"] + node_box["width"] / 2
    bar_centre = bar_box["x"] + bar_box["width"] / 2
    assert abs(node_centre - bar_centre) < 120

    # Clicking the empty canvas clears the selection and the toolbar with it.
    editor.evaluate(
        """() => document.getElementById('canvas').dispatchEvent(
             new PointerEvent('pointerdown', {bubbles: true, clientX: 5, clientY: 5, pointerId: 99}))"""
    )
    editor.wait_for_timeout(300)
    assert editor.locator("#node-toolbar").is_hidden()


def test_the_selected_node_shows_a_blue_rounded_outline(editor):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    outlines = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-nodes > g.node > rect.selection'))
             .map((r) => {
               const style = getComputedStyle(r);
               return {
                 hidden: r.hasAttribute('display'),
                 stroke: style.stroke,
                 fill: style.fill,
                 rx: parseFloat(r.getAttribute('rx')),
               };
             })"""
    )
    visible = [o for o in outlines if not o["hidden"]]
    assert len(visible) == 1
    # The blue of the accent, and nothing painted inside the outline.
    assert visible[0]["stroke"] == "rgb(37, 99, 235)"
    assert visible[0]["fill"] == "none"
    assert visible[0]["rx"] > 0


def test_the_round_button_under_the_node_adds_a_child(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    before = editor.locator("#layer-nodes > g.node").count()
    editor.locator("#layer-nodes > g.node > g.add-child:not([display]) circle").first.click()
    editor.wait_for_timeout(800)

    assert editor.locator("#layer-nodes > g.node").count() == before + 1

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    nodes = {node["text"]: node for node in payload["nodes"]}
    # The child keeps the colour of its branch.
    assert nodes["New idea"]["color"] == nodes["Branch A"]["color"]


def test_the_ai_action_says_that_no_provider_is_configured(editor):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    editor.click("#node-toolbar button[data-action='ai']")
    editor.wait_for_selector("#node-panel:not([hidden])")
    editor.wait_for_timeout(300)

    text = editor.locator("#node-panel").inner_text()
    assert "IA" in text
    assert "proveedor de IA" in text


# --------------------------------------------------------------------------- #
# Tasks
# --------------------------------------------------------------------------- #
def test_a_node_becomes_a_task_with_a_due_date_and_a_metric(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Leaf").first.click()
    editor.wait_for_timeout(300)

    editor.click("#node-toolbar button[data-action='more']")
    editor.wait_for_selector("#node-panel:not([hidden])")
    editor.click("#node-panel .panel-item:has-text('Convertir en tarea')")
    editor.wait_for_selector("#node-panel input[type='date']")

    editor.fill("#node-panel input[type='date']", "2026-03-01")
    editor.fill("#node-panel input[type='text']", "3 veces por semana")
    editor.select_option("#node-panel select", "daily")
    editor.click("#node-panel button:has-text('Guardar')")
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    leaf = [node for node in payload["nodes"] if node["text"] == "Leaf"][0]
    assert leaf["type"] == "task"
    assert leaf["due_date"] == "2026-03-01"
    assert leaf["metric"] == "3 veces por semana"
    assert leaf["frequency"] == "daily"

    # The tick box and the badges are on the canvas.
    assert editor.locator("#layer-nodes > g.node > g.task-check:not([display])").count() == 1


def test_a_task_can_be_ticked_off_and_the_state_survives_a_reload(editor, live_server, simple_map):
    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [node for node in payload["nodes"] if node["text"] == "Leaf"][0]
    api(live_server, "PATCH", "/api/nodes/%d" % leaf["id"], {"type": "task"})

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    editor.locator("#layer-nodes > g.node", has_text="Leaf").first.click()
    editor.wait_for_timeout(300)

    editor.locator("#layer-nodes > g.node > g.task-check:not([display])").first.click()
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [node for node in payload["nodes"] if node["text"] == "Leaf"][0]
    assert leaf["checked"] is True

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    checked = editor.evaluate(
        """() => Array.from(window.mindmap.state.nodes.values())
             .filter((n) => n.text === 'Leaf').map((n) => n.checked)"""
    )
    assert checked == [True]
    decoration = editor.evaluate(
        """() => {
             const group = Array.from(document.querySelectorAll('#layer-nodes > g.node'))
               .find((g) => g.querySelector('text').textContent === 'Leaf');
             return getComputedStyle(group.querySelector('text')).textDecorationLine;
           }"""
    )
    assert "line-through" in decoration


def test_any_node_can_be_struck_and_untoggled_from_more_options(editor, live_server, simple_map):
    original = editor.locator("#layer-nodes > g.node", has_text="Leaf").first
    node_id = original.get_attribute("data-id")
    node = editor.locator('#layer-nodes > g.node[data-id="%s"]' % node_id)
    node.click()
    editor.wait_for_timeout(300)

    editor.click("#node-toolbar button[data-action='more']")
    editor.wait_for_selector("#node-panel:not([hidden])")
    editor.click("#node-panel .panel-item:has-text('Tachar')")
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [item for item in payload["nodes"] if item["text"] == "Leaf"][0]
    assert leaf["checked"] is True
    struck = editor.evaluate(
        """(id) => {
             const group = document.querySelector(
               '#layer-nodes > g.node[data-id="' + id + '"]'
             );
             const text = group.querySelector('text');
             return {
               classes: group.getAttribute('class'),
               decoration: getComputedStyle(text).textDecorationLine,
             };
           }""",
        node_id,
    )
    assert "checked" in struck["classes"].split()
    assert "line-through" in struck["decoration"]

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    reloaded = editor.evaluate(
        """(id) => {
             const group = document.querySelector(
               '#layer-nodes > g.node[data-id="' + id + '"]'
             );
             return {
               classes: group.getAttribute('class'),
               decoration: getComputedStyle(group.querySelector('text')).textDecorationLine,
             };
           }""",
        node_id,
    )
    assert "checked" in reloaded["classes"].split()
    assert "line-through" in reloaded["decoration"]

    editor.locator('#layer-nodes > g.node[data-id="%s"]' % node_id).click()
    editor.wait_for_timeout(300)
    editor.click("#node-toolbar button[data-action='more']")
    editor.wait_for_selector("#node-panel:not([hidden])")
    editor.click("#node-panel .panel-item:has-text('Quitar tachado')")
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [item for item in payload["nodes"] if item["text"] == "Leaf"][0]
    assert leaf["checked"] is False
    cleared = editor.evaluate(
        """(id) => {
             const group = document.querySelector(
               '#layer-nodes > g.node[data-id="' + id + '"]'
             );
             return {
               classes: group.getAttribute('class'),
               decoration: getComputedStyle(group.querySelector('text')).textDecorationLine,
             };
           }""",
        node_id,
    )
    assert "checked" not in cleared["classes"].split()
    assert "line-through" not in cleared["decoration"]


def test_a_note_is_stored_and_shows_up_as_a_badge(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch B").first.click()
    editor.wait_for_timeout(300)

    editor.on("dialog", lambda dialog: dialog.accept("Revisar el presupuesto"))
    editor.click("#node-toolbar button[data-action='comment']")
    editor.wait_for_timeout(800)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    branch = [node for node in payload["nodes"] if node["text"] == "Branch B"][0]
    assert branch["note"] == "Revisar el presupuesto"

    assert editor.locator("#layer-nodes > g.node > g.badges:not([display])").count() == 1


def test_a_relation_draws_a_dashed_curve_to_the_other_node(editor, live_server, simple_map):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    editor.click("#node-toolbar button[data-action='relation']")
    editor.wait_for_selector("#node-panel .panel-item")
    editor.locator("#node-panel .panel-item", has_text="Branch B").first.click()
    editor.wait_for_timeout(800)

    assert editor.locator("#layer-relations path.relation").count() == 1

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    branch = [node for node in payload["nodes"] if node["text"] == "Branch A"][0]
    other = [node for node in payload["nodes"] if node["text"] == "Branch B"][0]
    assert branch["relation_to"] == other["id"]


# --------------------------------------------------------------------------- #
# The Mi Vida map of the specification
# --------------------------------------------------------------------------- #
def test_the_mi_vida_map_opens_with_fisica_selected(editor, live_server):
    spec = json.loads(
        (pathlib.Path(__file__).resolve().parents[2] / "app" / "data" / "mi-vida.json").read_text()
    )
    status, payload = api(live_server, "POST", "/api/maps/import-spec", spec)
    assert status == 201
    map_id = payload["map"]["id"]

    editor.goto("%s/maps/%d" % (live_server, map_id))
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    editor.wait_for_timeout(600)

    selected = editor.evaluate(
        """() => Array.from(window.mindmap.state.nodes.values())
             .filter((n) => n.selected).map((n) => n.text)"""
    )
    assert selected == ["Fisica"]
    assert editor.locator("#node-toolbar").is_visible()

    # The seven branches keep their colour.
    colours = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-edges path.edge'))
             .map((p) => p.getAttribute('stroke'))"""
    )
    assert len(set(colours)) == 7


def test_an_undo_does_not_wipe_the_task_metadata(editor, live_server, simple_map):
    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [node for node in payload["nodes"] if node["text"] == "Leaf"][0]
    api(live_server, "PATCH", "/api/nodes/%d" % leaf["id"],
        {"type": "task", "due_date": "2026-03-01", "metric": "3 veces", "frequency": "daily"})

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")

    # An unrelated change: a node is dragged.
    node = editor.locator("#layer-nodes > g.node", has_text="Branch B").first
    box = node.bounding_box()
    editor.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    editor.mouse.down()
    editor.mouse.move(box["x"] + box["width"] / 2 + 60, box["y"] + box["height"] / 2 + 20, steps=6)
    editor.mouse.up()
    editor.wait_for_timeout(700)

    # And now the drag is undone: the task data is still there.
    editor.click("#btn-undo")
    editor.wait_for_timeout(900)

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    leaf = [node for node in payload["nodes"] if node["text"] == "Leaf"][0]
    assert leaf["type"] == "task"
    assert leaf["due_date"] == "2026-03-01"
    assert leaf["metric"] == "3 veces"
    assert leaf["frequency"] == "daily"


# --------------------------------------------------------------------------- #
# The connectors must never cross a label
# --------------------------------------------------------------------------- #
def test_no_connector_crosses_the_text_of_another_node(editor):
    # The bug of the report: the lines went through the words and the whole
    # map looked crossed out. The opaque pill behind every label is what
    # keeps the lines out of the text.
    crossings = editor.evaluate(
        """() => {
          const labels = Array.from(document.querySelectorAll('#layer-nodes > g.node')).map((g) => {
            const box = g.querySelector('text').getBoundingClientRect();
            return { id: g.getAttribute('data-id'), x: box.x, y: box.y, w: box.width, h: box.height };
          });
          const found = [];
          Array.from(document.querySelectorAll('#layer-edges path.edge')).forEach((edge) => {
            const length = edge.getTotalLength();
            for (let step = 0; step <= 60; step++) {
              const point = edge.getPointAtLength((length * step) / 60);
              const screen = point.matrixTransform(edge.getScreenCTM());
              labels.forEach((label) => {
                if (label.w === 0 || label.h === 0) { return; }
                const inside =
                  screen.x > label.x + 3 && screen.x < label.x + label.w - 3 &&
                  screen.y > label.y + 3 && screen.y < label.y + label.h - 3;
                if (inside) { found.push(label.id); }
              });
            }
          });
          return Array.from(new Set(found));
        }"""
    )
    assert crossings == []


def test_every_label_sits_on_an_opaque_pill(editor):
    # The pill takes the colour of the canvas: invisible on a clean canvas,
    # but it hides the lines that pass under the text.
    pills = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-nodes > g.node > rect.label-bg'))
             .map((r) => getComputedStyle(r).fill)"""
    )
    assert pills
    canvas = editor.evaluate(
        "() => getComputedStyle(document.getElementById('canvas-wrap')).backgroundColor"
    )
    assert all(pill == canvas for pill in pills)


def test_a_label_and_its_junction_circle_do_not_overlap(editor):
    # The circle marks the split of a branch: the text starts after it.
    overlaps = editor.evaluate(
        """() => {
          const found = [];
          Array.from(document.querySelectorAll('#layer-nodes > g.node')).forEach((g) => {
            const circle = g.querySelector('circle');
            if (circle.hasAttribute('display')) { return; }
            const text = g.querySelector('text').getBoundingClientRect();
            const dot = circle.getBoundingClientRect();
            const hit = !(dot.right < text.left || dot.left > text.right ||
                          dot.bottom < text.top || dot.top > text.bottom);
            if (hit) { found.push(g.getAttribute('data-id')); }
          });
          return found;
        }"""
    )
    assert overlaps == []


# --------------------------------------------------------------------------- #
# Contrast: a louder selection, a quieter struck node
# --------------------------------------------------------------------------- #
def test_the_selection_outline_is_thicker_than_before(editor):
    editor.locator("#layer-nodes > g.node", has_text="Branch A").first.click()
    editor.wait_for_timeout(300)

    widths = editor.evaluate(
        """() => Array.from(document.querySelectorAll('#layer-nodes > g.node > rect.selection'))
             .filter((r) => !r.hasAttribute('display'))
             .map((r) => parseFloat(getComputedStyle(r).strokeWidth))"""
    )
    assert len(widths) == 1
    assert widths[0] >= 2.5


def _strike_the_leaf(editor):
    """Strike the leaf of the map and return the id of its node."""
    node = editor.locator("#layer-nodes > g.node", has_text="Leaf").first
    node_id = node.get_attribute("data-id")
    node.click()
    editor.wait_for_timeout(300)
    editor.click("#node-toolbar button[data-action='more']")
    editor.wait_for_selector("#node-panel:not([hidden])")
    editor.click("#node-panel .panel-item:has-text('Tachar')")
    editor.wait_for_timeout(800)
    return node_id


def _label_style(editor, node_id):
    """The computed style of the label of a node."""
    return editor.evaluate(
        """(id) => {
             const group = document.querySelector(
               '#layer-nodes > g.node[data-id="' + id + '"]'
             );
             const style = getComputedStyle(group.querySelector('text'));
             return {
               decoration: style.textDecorationLine,
               opacity: parseFloat(style.opacity),
             };
           }""",
        node_id,
    )


def test_a_struck_node_recedes_and_stays_that_way_after_a_reload(editor):
    node_id = _strike_the_leaf(editor)

    struck = _label_style(editor, node_id)
    assert "line-through" in struck["decoration"]
    assert struck["opacity"] < 1

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    reloaded = _label_style(editor, node_id)
    assert "line-through" in reloaded["decoration"]
    assert reloaded["opacity"] < 1


def test_a_checked_and_selected_node_keeps_a_visible_outline(editor):
    node_id = _strike_the_leaf(editor)
    editor.locator('#layer-nodes > g.node[data-id="%s"]' % node_id).click()
    editor.wait_for_timeout(300)

    result = editor.evaluate(
        """(id) => {
             const group = document.querySelector(
               '#layer-nodes > g.node[data-id="' + id + '"]'
             );
             const outline = group.querySelector('rect.selection');
             const style = getComputedStyle(outline);
             return {
               hidden: outline.hasAttribute('display'),
               stroke: style.stroke,
               strokeWidth: parseFloat(style.strokeWidth),
               opacity: parseFloat(getComputedStyle(group.querySelector('text')).opacity),
             };
           }""",
        node_id,
    )
    assert result["hidden"] is False
    assert result["stroke"] != "none"
    assert result["strokeWidth"] >= 2.5
    # The label recedes, the outline does not.
    assert result["opacity"] < 1
