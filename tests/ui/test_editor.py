"""UI tests: the editor driven in a real browser.

These cover what the Python unit tests cannot see: the drawing, the gestures
and the round trip from the browser to the database.
"""

from __future__ import annotations

import json
import urllib.request

from tests.ui.conftest import api, node_boxes, overlaps


def _status(page, live_server, path):
    with urllib.request.urlopen(live_server + path) as response:
        return response.status, json.loads(response.read().decode())


# --------------------------------------------------------------------------- #
# Drawing
# --------------------------------------------------------------------------- #
def test_the_editor_draws_the_tree(editor):
    assert editor.locator("#layer-nodes > g.node").count() == 4
    assert editor.locator("#layer-edges path.edge").count() == 3


def test_a_junction_circle_marks_every_split(editor):
    # Only a node that actually splits carries a circle: the central topic
    # and every leaf stay without one.
    circles = editor.locator("#layer-nodes > g.node circle:not([display])")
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
    sides = [node["side"] for node in payload["nodes"] if node["parent_id"] is not None]
    assert -1 in sides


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


def test_auto_arrange_spreads_the_branches_on_both_sides(editor):
    editor.click("#btn-arrange")
    editor.wait_for_timeout(700)

    sides = editor.evaluate(
        """() => {
             const st = window.mindmap.state;
             const rootId = Array.from(st.nodes.values()).find((n) => n.parent_id === null).id;
             return Array.from(st.nodes.values())
               .filter((n) => n.parent_id === rootId)
               .map((n) => Math.sign(st.positions.get(n.id).x));
           }"""
    )
    assert -1 in sides and 1 in sides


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
