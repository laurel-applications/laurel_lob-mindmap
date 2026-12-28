"""UI tests: importing, renaming and deleting maps from the browser."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

import pytest

from tests.ui.conftest import api


def _tree_texts(node):
    if not node:
        return []
    return [node["text"]] + [
        text for child in node.get("children", []) for text in _tree_texts(child)
    ]


def test_importing_exported_json_opens_a_new_map(page, live_server, simple_map, tmp_path):
    status, exported = api(live_server, "GET", "/api/maps/%d/export.json" % simple_map)
    assert status == 200
    export_file = tmp_path / "export.json"
    export_file.write_text(json.dumps(exported), encoding="utf-8")

    page.goto(live_server + "/")
    page.set_input_files("#import-file", str(export_file))
    page.click("#btn-import")
    page.wait_for_url(re.compile(r"/maps/\d+$"))
    new_id = int(page.url.rstrip("/").rsplit("/", 1)[-1])
    assert new_id != simple_map
    page.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")

    status, imported = api(live_server, "GET", "/api/maps/%d" % new_id)
    assert status == 200
    assert imported["map"]["title"] == exported["title"]
    assert sorted(node["text"] for node in imported["nodes"]) == sorted(
        _tree_texts(exported["root"])
    )


def test_importing_opml_opens_the_new_map(page, live_server, simple_map, tmp_path):
    opml = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<opml version='2.0'><head><title>Imported OPML</title></head>"
        "<body><outline text='Root'><outline text='Child'/></outline></body></opml>"
    )
    opml_file = tmp_path / "map.opml"
    opml_file.write_text(opml, encoding="utf-8")

    page.goto(live_server + "/")
    page.set_input_files("#import-file", str(opml_file))
    page.click("#btn-import")
    page.wait_for_url(re.compile(r"/maps/\d+$"))
    map_id = int(page.url.rstrip("/").rsplit("/", 1)[-1])
    page.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")

    status, imported = api(live_server, "GET", "/api/maps/%d" % map_id)
    assert status == 200
    assert imported["map"]["title"] == "Imported OPML"
    assert {node["text"] for node in imported["nodes"]} == {"Root", "Child"}


def test_importing_invalid_json_shows_the_error_inline(
    page, live_server, simple_map, tmp_path
):
    broken = tmp_path / "broken.json"
    broken.write_text("{not valid json", encoding="utf-8")

    page.goto(live_server + "/")
    page.set_input_files("#import-file", str(broken))
    page.click("#btn-import")
    page.wait_for_function(
        "document.getElementById('import-status').textContent.includes('Invalid JSON')"
    )

    assert page.url == live_server + "/"
    assert page.locator("#import-status").is_visible()
    assert "Invalid JSON" in page.locator("#import-status").text_content()
    assert page.locator("#import-status").get_attribute("aria-live") == "polite"


def test_deleting_a_map_from_the_index_removes_it(page, live_server, simple_map):
    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)
    assert row.count() == 1

    page.on("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        row.locator('button[aria-label="Delete map"]').click()

    assert page.locator('a[href="/maps/%d"]' % simple_map).count() == 0
    status, _ = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 404
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen("%s/maps/%d" % (live_server, simple_map))
    assert caught.value.code == 404


def test_renaming_a_map_from_the_index_persists_the_title(
    page, live_server, simple_map
):
    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)

    page.on("dialog", lambda dialog: dialog.accept("Renamed from index"))
    row.locator('button[aria-label="Rename map"]').click()
    page.wait_for_function(
        """(id) => {
             const link = document.querySelector('.map-list a[href="/maps/' + id + '"]');
             const title = link && link.querySelector('.map-title');
             return !!title && title.textContent === 'Renamed from index';
           }""",
        arg=simple_map,
    )

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    assert payload["map"]["title"] == "Renamed from index"

    page.reload()
    assert (
        page.locator('.map-list a[href="/maps/%d"] .map-title' % simple_map).text_content()
        == "Renamed from index"
    )


def test_duplicating_a_map_from_the_index_creates_a_second_map(
    page, live_server, simple_map
):
    status, before = api(live_server, "GET", "/api/maps")
    assert status == 200
    before_ids = {m["id"] for m in before["maps"]}

    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)
    assert row.count() == 1

    row.locator('button[aria-label="Duplicate map"]').click()

    page.wait_for_function(
        "(count) => document.querySelectorAll('.map-list li').length === count",
        arg=len(before_ids) + 1,
    )

    status, after = api(live_server, "GET", "/api/maps")
    assert status == 200
    new_maps = [m for m in after["maps"] if m["id"] not in before_ids]
    assert len(new_maps) == 1
    copy_id = new_maps[0]["id"]

    # Both maps are in the list.
    assert page.locator('.map-list a[href="/maps/%d"]' % simple_map).count() == 1
    assert page.locator('.map-list a[href="/maps/%d"]' % copy_id).count() == 1

    # The copy holds the same tree.
    status, original = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    status, duplicate = api(live_server, "GET", "/api/maps/%d" % copy_id)
    assert status == 200
    assert len(duplicate["nodes"]) == len(original["nodes"])
    assert sorted(n["text"] for n in duplicate["nodes"]) == sorted(
        n["text"] for n in original["nodes"]
    )


def test_a_failed_duplication_is_reported_inline(page, live_server, simple_map):
    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)

    page.route(
        "**/api/maps/%d/duplicate" % simple_map,
        lambda route: route.fulfill(
            status=500, content_type="application/json", body='{"error": "Boom"}'
        ),
    )

    row.locator('button[aria-label="Duplicate map"]').click()
    page.wait_for_function(
        """(id) => {
             const status = document.querySelector('[data-map-status="' + id + '"]');
             return !!status && status.textContent.length > 0;
           }""",
        arg=simple_map,
    )

    status = row.locator(".map-status")
    assert "Boom" in status.text_content()
    assert "error" in (status.get_attribute("class") or "")


def test_the_row_actions_are_icon_only_buttons(page, live_server, simple_map):
    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)

    for label in ("Rename map", "Duplicate map", "Delete map"):
        button = row.locator('button[aria-label="%s"]' % label)
        assert button.count() == 1
        # The icon is the only thing the button shows.
        icon = button.locator('span[aria-hidden="true"]')
        assert icon.count() == 1
        assert icon.text_content().strip() != ""
        assert button.text_content().strip() == icon.text_content().strip()
        # The title still names the action.
        assert button.get_attribute("title") == label


def test_the_rows_drawn_by_javascript_are_icon_only_too(page, live_server, simple_map):
    status, before = api(live_server, "GET", "/api/maps")
    assert status == 200

    page.goto(live_server + "/")
    row = page.locator('li:has(a[href="/maps/%d"])' % simple_map)
    row.locator('button[aria-label="Duplicate map"]').click()
    page.wait_for_function(
        "(count) => document.querySelectorAll('.map-list li').length === count",
        arg=len(before["maps"]) + 1,
    )

    rows = page.evaluate(
        """() => Array.from(document.querySelectorAll('.map-list li')).map((li) =>
              Array.from(li.querySelectorAll('button')).map((b) => ({
                 aria: b.getAttribute('aria-label'),
                 title: b.getAttribute('title'),
                 text: b.textContent.trim(),
                 icon: (b.querySelector('span[aria-hidden="true"]') || {}).textContent
              })))"""
    )
    assert rows
    for buttons in rows:
        assert [button["aria"] for button in buttons] == [
            "Rename map",
            "Duplicate map",
            "Delete map",
        ]
        for button in buttons:
            assert button["text"] == button["icon"]
            assert button["text"] != ""
            assert button["title"] == button["aria"]


def test_the_index_cards_show_icons_next_to_their_labels(page, live_server, simple_map):
    page.goto(live_server + "/")

    create = page.locator(".new-map-form button[type=submit]")
    assert create.count() == 1
    assert create.locator('span[aria-hidden="true"]').count() == 1
    assert "Create map" in create.text_content()

    importer = page.locator("#btn-import")
    assert importer.count() == 1
    assert importer.locator('span[aria-hidden="true"]').count() == 1
    assert "Import" in importer.text_content()


def test_renaming_a_map_from_the_editor_updates_the_header_and_document_title(
    editor, live_server, simple_map
):
    assert editor.locator("#map-title").get_attribute("title") == "Click to rename"

    editor.on("dialog", lambda dialog: dialog.accept("Renamed in editor"))
    editor.click("#map-title")
    editor.wait_for_function(
        "document.getElementById('map-title').textContent === 'Renamed in editor'"
    )

    assert editor.locator("#map-title").text_content() == "Renamed in editor"
    assert editor.title() == "Renamed in editor · Mind Map"
    assert editor.evaluate("() => window.mindmap.state.map.title") == "Renamed in editor"

    status, payload = api(live_server, "GET", "/api/maps/%d" % simple_map)
    assert status == 200
    assert payload["map"]["title"] == "Renamed in editor"

    editor.reload()
    editor.wait_for_function("window.mindmap && window.mindmap.state.nodes.size > 0")
    assert editor.locator("#map-title").text_content() == "Renamed in editor"
    assert editor.title() == "Renamed in editor · Mind Map"
