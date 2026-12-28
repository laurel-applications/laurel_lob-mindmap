"""UI tests: the map comments drawer on the right of the editor."""

from __future__ import annotations

from tests.ui.conftest import api


def open_drawer(editor):
    """Open the comments drawer through the handle on the right."""
    editor.click("#btn-toggle-comments")
    editor.wait_for_function(
        "() => { const d = document.getElementById('comments-drawer'); return !!d && !d.hidden; }"
    )


def add_a_comment(editor, live_server, map_id, description):
    """Create a comment through the API and show it in the drawer."""
    status, _ = api(
        live_server,
        "POST",
        "/api/maps/%d/comments" % map_id,
        {"description": description},
    )
    assert status == 201
    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    open_drawer(editor)
    editor.wait_for_selector("#comment-list .comment-item")


def track_deletes(editor):
    """Record every DELETE request the page sends to the comments API."""
    deletes = []

    def handler(request):
        if request.method == "DELETE" and "/comments/" in request.url:
            deletes.append(request.url)

    editor.on("request", handler)
    return deletes


def catch_dialog(editor, accept):
    """Answer the next confirmation dialog; returns the messages it showed."""
    messages = []

    def handler(dialog):
        messages.append(dialog.message)
        if accept:
            dialog.accept()
        else:
            dialog.dismiss()

    editor.on("dialog", handler)
    return messages, handler


def test_the_drawer_starts_hidden_and_the_handle_is_visible(editor):
    assert editor.locator("#comments-drawer").count() == 1
    assert editor.locator("#comments-drawer").is_hidden()
    assert editor.locator("#btn-toggle-comments").is_visible()
    assert editor.locator("#comment-input").is_hidden()
    assert editor.locator("#comment-list").is_hidden()


def test_the_handle_opens_the_drawer_and_the_close_button_closes_it(editor):
    toggle = editor.locator("#btn-toggle-comments")
    assert toggle.get_attribute("aria-expanded") == "false"

    editor.click("#btn-toggle-comments")
    editor.wait_for_function(
        "() => { const d = document.getElementById('comments-drawer'); return !!d && !d.hidden; }"
    )
    assert editor.locator("#comments-drawer").is_visible()
    assert editor.locator("#comment-input").is_visible()
    assert editor.locator("#btn-add-comment").is_visible()
    assert editor.locator("#comment-empty").is_visible()
    assert editor.locator("#comment-status").count() == 1
    assert editor.locator("#comment-list").count() == 1
    assert toggle.get_attribute("aria-expanded") == "true"
    assert "active" in (toggle.get_attribute("class") or "")

    editor.click("#btn-close-comments")
    editor.wait_for_function(
        "() => { const d = document.getElementById('comments-drawer'); return !!d && d.hidden; }"
    )
    assert editor.locator("#comments-drawer").is_hidden()
    assert toggle.get_attribute("aria-expanded") == "false"
    assert "active" not in (toggle.get_attribute("class") or "")


def test_the_handle_toggles_the_drawer_closed_again(editor):
    open_drawer(editor)
    editor.click("#btn-toggle-comments")
    editor.wait_for_function(
        "() => { const d = document.getElementById('comments-drawer'); return !!d && d.hidden; }"
    )
    assert editor.locator("#comments-drawer").is_hidden()


def test_the_comments_are_not_inside_the_toolbar_any_more(editor):
    assert editor.evaluate("() => !document.querySelector('aside.toolbar #comment-input')")
    assert editor.evaluate("() => !document.querySelector('aside.toolbar #comment-list')")
    assert editor.evaluate("() => !document.querySelector('aside.toolbar #comments-section')")
    assert editor.evaluate(
        """() => {
             const toolbar = document.getElementById('toolbar');
             const drawer = document.getElementById('comments-drawer');
             return !toolbar.contains(drawer) && drawer.contains(document.getElementById('comment-input'));
           }"""
    )


def test_the_open_drawer_sits_to_the_right_of_the_canvas(editor):
    open_drawer(editor)
    assert editor.evaluate(
        """() => {
             const drawer = document.getElementById('comments-drawer').getBoundingClientRect();
             const canvas = document.getElementById('canvas-wrap').getBoundingClientRect();
             return drawer.left >= canvas.right - 1;
           }"""
    )
    assert editor.evaluate(
        """() => {
             const drawer = document.getElementById('comments-drawer').getBoundingClientRect();
             const toolbar = document.getElementById('toolbar').getBoundingClientRect();
             return drawer.left >= toolbar.right - 1;
           }"""
    )


def test_escape_closes_the_drawer_only_outside_a_text_field(editor):
    open_drawer(editor)

    # The caret is in the textarea: the typing guard keeps the drawer open.
    editor.click("#comment-input")
    editor.keyboard.press("Escape")
    editor.wait_for_timeout(200)
    assert editor.locator("#comments-drawer").is_visible()

    # The focus leaves the text field, so Escape closes the drawer.
    editor.evaluate("() => document.getElementById('btn-toggle-comments').focus()")
    editor.keyboard.press("Escape")
    editor.wait_for_function(
        "() => { const d = document.getElementById('comments-drawer'); return !!d && d.hidden; }"
    )
    assert editor.locator("#comments-drawer").is_hidden()


def test_on_a_narrow_viewport_the_drawer_overlays_the_canvas(editor):
    editor.set_viewport_size({"width": 620, "height": 900})
    editor.wait_for_timeout(200)
    before = editor.evaluate(
        "() => document.getElementById('canvas-wrap').getBoundingClientRect().width"
    )

    open_drawer(editor)
    after = editor.evaluate(
        "() => document.getElementById('canvas-wrap').getBoundingClientRect().width"
    )
    # The canvas keeps its room: the drawer floats above it.
    assert after == before
    assert editor.evaluate(
        """() => {
             const drawer = document.getElementById('comments-drawer').getBoundingClientRect();
             const editor = document.getElementById('editor').getBoundingClientRect();
             return drawer.right >= editor.right - 1 && drawer.left < editor.right;
           }"""
    )
    assert editor.locator("#comment-input").is_visible()


def test_the_count_badge_follows_the_number_of_comments(editor, live_server, simple_map):
    assert editor.locator("#comment-count").inner_text().strip() == "0"

    open_drawer(editor)
    editor.fill("#comment-input", "Buy milk")
    editor.click("#btn-add-comment")
    editor.wait_for_selector("#comment-list .comment-item")
    assert editor.locator("#comment-count").inner_text().strip() == "1"

    status, _ = api(
        live_server,
        "POST",
        "/api/maps/%d/comments" % simple_map,
        {"description": "Call the bank"},
    )
    assert status == 201
    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert editor.locator("#comment-count").inner_text().strip() == "2"


def test_dismissing_the_confirmation_keeps_the_comment(editor, live_server, simple_map):
    add_a_comment(editor, live_server, simple_map, "Temporary reminder")
    deletes = track_deletes(editor)

    messages, handler = catch_dialog(editor, accept=False)
    editor.click("#comment-list .comment-item .comment-delete")
    editor.remove_listener("dialog", handler)

    assert messages == ["Delete this comment?"]
    editor.wait_for_timeout(300)
    assert editor.locator("#comment-list .comment-item").count() == 1
    assert "Temporary reminder" in editor.locator("#comment-list").inner_text()
    assert deletes == []

    status, payload = api(live_server, "GET", "/api/maps/%d/comments" % simple_map)
    assert status == 200
    assert [c["description"] for c in payload["comments"]] == ["Temporary reminder"]
    assert editor.locator("#comment-count").inner_text().strip() == "1"


def test_accepting_the_confirmation_deletes_the_comment(editor, live_server, simple_map):
    add_a_comment(editor, live_server, simple_map, "Temporary reminder")

    messages, handler = catch_dialog(editor, accept=True)
    editor.click("#comment-list .comment-item .comment-delete")
    editor.remove_listener("dialog", handler)

    assert messages == ["Delete this comment?"]
    editor.wait_for_function(
        "document.querySelectorAll('#comment-list .comment-item').length === 0"
    )
    assert editor.locator("#comment-empty").is_visible()
    assert editor.locator("#comment-count").inner_text().strip() == "0"

    status, payload = api(live_server, "GET", "/api/maps/%d/comments" % simple_map)
    assert status == 200
    assert payload["comments"] == []


def test_adding_a_comment_shows_it_and_persists_after_reload(editor, live_server, simple_map):
    open_drawer(editor)
    editor.fill("#comment-input", "Call the bank tomorrow")
    editor.click("#btn-add-comment")
    editor.wait_for_selector("#comment-list .comment-item")

    item = editor.locator("#comment-list .comment-item").first
    assert "Call the bank tomorrow" in item.inner_text()
    timestamp = item.locator("time.comment-time")
    assert timestamp.text_content().strip() != ""
    assert timestamp.get_attribute("datetime")
    assert editor.input_value("#comment-input") == ""

    # The panel sits on the right side of the editor.
    assert editor.evaluate(
        """() => {
             const panel = document.getElementById('comments-section').getBoundingClientRect();
             const canvas = document.getElementById('canvas-wrap').getBoundingClientRect();
             return panel.left >= canvas.right - 1;
           }"""
    )

    status, payload = api(live_server, "GET", "/api/maps/%d/comments" % simple_map)
    assert status == 200
    assert [c["description"] for c in payload["comments"]] == ["Call the bank tomorrow"]
    assert timestamp.get_attribute("datetime") == payload["comments"][0]["created_at"]

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    # The drawer always starts closed, so it has to be opened again.
    assert editor.locator("#comments-drawer").is_hidden()
    open_drawer(editor)
    editor.wait_for_selector("#comment-list .comment-item")
    assert "Call the bank tomorrow" in editor.locator("#comment-list").inner_text()


def test_deleting_a_comment_removes_it(editor, live_server, simple_map):
    add_a_comment(editor, live_server, simple_map, "Temporary reminder")

    messages, handler = catch_dialog(editor, accept=True)
    editor.click("#comment-list .comment-item .comment-delete")
    editor.remove_listener("dialog", handler)

    assert messages == ["Delete this comment?"]
    editor.wait_for_function(
        "document.querySelectorAll('#comment-list .comment-item').length === 0"
    )

    assert editor.locator("#comment-empty").is_visible()
    status, payload = api(live_server, "GET", "/api/maps/%d/comments" % simple_map)
    assert status == 200
    assert payload["comments"] == []


def test_typing_shortcuts_in_the_comment_box_does_not_touch_the_map(
    editor, live_server, simple_map
):
    node = editor.locator("#layer-nodes > g.node", has_text="Branch A").first
    node.click()
    editor.wait_for_timeout(300)
    selected_before = editor.evaluate("() => Array.from(window.mindmap.state.selected)")
    count_before = editor.locator("#layer-nodes > g.node").count()

    open_drawer(editor)
    editor.click("#comment-input")
    editor.keyboard.type("abc")
    editor.keyboard.press("Backspace")
    editor.keyboard.press("Delete")
    assert editor.input_value("#comment-input") == "ab"

    # Ctrl+Z must not undo the map while the caret is in the comment box.
    editor.keyboard.press("Control+z")
    assert editor.locator("#layer-nodes > g.node").count() == count_before
    assert editor.evaluate("() => Array.from(window.mindmap.state.selected)") == selected_before

    # Tab moves the focus normally instead of adding a child node.
    editor.keyboard.press("Tab")
    editor.wait_for_timeout(200)
    assert editor.locator("#layer-nodes > g.node").count() == count_before
    assert editor.evaluate("() => Array.from(window.mindmap.state.selected)") == selected_before

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    assert len(payload["nodes"]) == count_before


def test_comments_are_isolated_per_map(editor, live_server, simple_map):
    status, payload = api(live_server, "POST", "/api/maps", {"title": "Other map"})
    assert status == 201
    other_id = payload["id"]
    status, _ = api(
        live_server,
        "POST",
        "/api/maps/%d/comments" % simple_map,
        {"description": "Only in A"},
    )
    assert status == 201
    status, _ = api(
        live_server,
        "POST",
        "/api/maps/%d/comments" % other_id,
        {"description": "Only in B"},
    )
    assert status == 201

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    open_drawer(editor)
    editor.wait_for_selector("#comment-list .comment-item")
    assert "Only in A" in editor.locator("#comment-list").inner_text()
    assert "Only in B" not in editor.locator("#comment-list").inner_text()

    editor.goto("%s/maps/%d" % (live_server, other_id))
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    open_drawer(editor)
    editor.wait_for_selector("#comment-list .comment-item")
    assert "Only in B" in editor.locator("#comment-list").inner_text()
    assert "Only in A" not in editor.locator("#comment-list").inner_text()
