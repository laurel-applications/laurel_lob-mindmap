# Duplicate a mind map + icons on the map list

## Objective

1. Every map in the index can be **duplicated** (a full copy: nodes, exact
   placement, task metadata and comments).
2. The buttons of the map list (and the index cards) get **icons**, so the
   actions read at a glance.

## Why

The user asked for a way to duplicate a mind map and for icons on the map
list buttons.

## Scope

- `app/services.py`
  - `duplicate_map(mind_map)` -> a new map that is a faithful copy:
    same tree (text, colours, metadata, `pos_x`/`pos_y`, `pinned`, `side`,
    `y_offset`), same comments (with their original timestamps) and a title
    of the form `<title> (copy)`. If that title already exists, use
    `<title> (copy 2)`, `(copy 3)`, ...
  - Implementation: reuse the export tree (`tree_from_nodes`) and the
    importer (`import_map`), which already carry placement, metadata and
    comments. The source map must stay untouched.
- `app/api.py`
  - `POST /api/maps/<int:map_id>/duplicate` -> 201 with the new map
    serialized; 404 when the map does not exist.
- `app/templates/index.html`
  - Every row gets a **Duplicate** button next to Rename and Delete.
  - The index buttons get icons: Rename, Duplicate, Delete and the card
    buttons (new map, import). Icons are decorative (`aria-hidden="true"`)
    and every button keeps its text label, so the accessible name and the
    existing tests keep working.
- `app/static/js/maps.js`
  - The Duplicate button calls the API and refreshes the list (re-render the
    rows from `GET /api/maps`, or reload the page). Errors go to the inline
    `.map-status` element of that row, like the other actions.
- `app/static/css/app.css`
  - Style the icon buttons consistently (`icon + label` in one button,
    aligned baseline, no layout jump in the narrow layout).
- Tests: `tests/test_services.py`, `tests/test_api.py`, `tests/ui/test_maps.py`.
- Docs: README feature rows.

## Out of scope

- Duplicating a node inside the editor (there is already a duplicate action
  in the node panel).
- Renaming the copy afterwards (the index already offers Rename).
- Any change to the comment API.

## Constraints

- Keep every existing uncommitted change intact (map management, strike,
  outline, grid, map comments, import positions, comments drawer). Do not
  revert, commit, push or touch unrelated work.
- TDD mode: enabled (inherited from `odd/tasks/mindmap-clone.md`): failing
  tests first, then the implementation.
- Test runner: `.venv/bin/python -m pytest`. Baseline: 298 passed, 97.42%
  (the drawer work may add tests on top of that).
- Do not restart or kill the live server on port 5000: the parent does it.
- Do not duplicate any map in the live database during the tests: work with
  the test fixtures.
- UI copy in English.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | RED tests for the duplicate service/API and for the index buttons | delegated direct |
| T2 | `duplicate_map` service + `POST /api/maps/<id>/duplicate` | delegated direct |
| T3 | Duplicate button in the index row, list refresh and inline errors | delegated direct |
| T4 | Icons on the map list buttons and their styles | delegated direct |
| T5 | README wording, full suite, syntax checks, evidence in this document | delegated direct |

## Acceptance criteria

- Duplicating a map creates a second map with the same node count, the same
  texts, the same placement and the same comments; the original map is
  untouched.
- The copy is titled `<title> (copy)`, and a second copy of the same map is
  titled `<title> (copy 2)`.
- The new map appears in the index right after the duplication.
- Duplicating an unknown map returns 404.
- Every list button shows an icon plus its text label; the icons are hidden
  from assistive technology (`aria-hidden="true"`).
- The existing Rename/Delete behaviour and tests keep working.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: requested by the user. Implementation pending.
- 2026-12-26: TDD RED observed before the implementation.
  - `tests/test_services.py` (6 new tests) and `tests/test_api.py`
    (2 new tests):
    `.venv/bin/python -m pytest tests/test_services.py tests/test_api.py --no-cov -q`
    -> **8 failed**:
    - `test_duplicate_map_copies_every_node_with_its_detail`
    - `test_duplicate_map_copies_the_comments_with_their_timestamps`
    - `test_duplicate_map_leaves_the_original_untouched`
    - `test_duplicate_map_titles_the_copy`
    - `test_the_second_copy_of_a_map_is_numbered`
    - `test_duplicate_map_keeps_the_placement_pinned`
      -> `AttributeError: module 'app.services' has no attribute 'duplicate_map'`
    - `test_duplicate_map_returns_the_new_map` -> `assert 404 == 201`
    - `test_duplicate_unknown_map_returns_404` ->
      `TypeError: argument of type 'NoneType' is not a container or iterable`
  - `tests/ui/test_maps.py` (4 new tests):
    `.venv/bin/python -m pytest tests/ui/test_maps.py --no-cov -q`
    -> **4 failed**: the Duplicate button does not exist, the failure is not
    reported inline and the buttons carry no icon
    (`assert 0 == 1` for `span[aria-hidden="true"]`).
- 2026-12-26: implementation completed:
  - `app/services.py`: `duplicate_map(mind_map)` builds the copy from the
    export tree (`tree_from_nodes`) and the importer (`import_map`), so the
    colours, the task metadata, the placement (`pos_x`/`pos_y`, `pinned`,
    `side`, `y_offset`), the `collapsed` flag and the comments (with their
    original timestamps) all travel with it. The title comes from
    `_copy_title()`: `<title> (copy)`, and `<title> (copy 2)`,
    `<title> (copy 3)`, ... when the name is taken (`_title_taken()`). The
    suffix is trimmed so the title still fits the 200 character column. The
    source map is never modified.
  - `app/api.py`: `POST /api/maps/<int:map_id>/duplicate` -> 201 with
    `services.serialize_map(duplicate)`, 404 for an unknown map.
  - `app/templates/index.html`: a **Duplicate** button next to Rename and
    Delete; every button of the index carries an icon inside a
    `<span class="icon" aria-hidden="true">` (Rename `✏️`, Duplicate `📋`,
    Delete `🗑️`, New map `➕`, Import `📥`) and keeps its visible label.
  - `app/static/js/maps.js`: the row buttons are bound with one delegated
    listener on `document` (the rows are redrawn after a duplication), the
    Duplicate button posts to the API, disables itself while the request is
    in flight and reports a failure in the `.map-status` of its row. On
    success the list is redrawn from `GET /api/maps`, so the copy shows up
    without a full reload.
  - `app/static/css/app.css`: `.link-button` and `button.primary` are
    `inline-flex` with a small gap and an aligned icon (`.icon`,
    `line-height: 1`), `.map-actions` wraps on a narrow viewport and the
    title input of the new map form may shrink (`min-width: 0`), which
    removes the horizontal overflow of the card at 320px.
  - `README.md`: the Map management row describes the duplication and the
    icons, and the API table lists the new endpoint.
- 2026-12-26: verification evidence:
  - `node --check app/static/js/editor.js` -> OK.
  - `node --check app/static/js/maps.js` -> OK.
  - `.venv/bin/python -m pytest tests/test_services.py tests/test_api.py --no-cov`
    -> **135 passed**.
  - `.venv/bin/python -m pytest tests/ui/test_maps.py --no-cov` -> **10 passed**.
  - `.venv/bin/python -m pytest` -> **320 passed**, coverage **97.48%**
    (gate 90%; baseline was 308 passed / 97.42%).
  - Visual check with a throwaway Playwright script (screenshots in
    `/tmp/opencode`): wide viewport -> the three row buttons show the pencil,
    the clipboard and the trash next to their labels; the copy appears on top
    of the list with the same node count and the same timestamp format; dark
    theme looks right; at 320px the buttons wrap and the horizontal overflow
    is 0.
  - `⧉` (U+29C9) was the first candidate for the Duplicate icon, but it is
    an illegible blob at 13px, so `📋` (U+1F4CB) is used instead.
- 2026-12-26: the live server on port 5000 was left untouched. It still
  needs a restart by the parent: the new route and the new template/static
  assets are only picked up after a restart.
- 2026-12-26: parent verification, plus one extra fix found while checking
  the live page:
  - The index showed an empty node count (`" nodes · 2026-12-27 03:25"`):
    the template reads `{{ m.node_count }}` but `m` is the model, and the
    model had no such attribute (it only existed in `to_dict`). Fixed with a
    `node_count` property on `MindMap` (and `to_dict` now uses it), plus a
    page test asserting the index shows "3 nodes" for the sample map. The
    live index now shows `45 nodes · 2026-12-27 03:25`.
  - Live check of the duplicate route against map 3: `POST /api/maps/3/duplicate`
    -> 201, title `Mi vida 2025 (copy)`, 45 nodes, **0 placement differences**
    against the original; a second copy is titled `Mi vida 2025 (copy 2)`.
    Both temporary copies were deleted afterwards (the live database keeps
    only the maps 3 and 4).
  - The rendered index rows carry the icons: `✏️ Rename`, `📋 Duplicate`,
    `🗑️ Delete` (plus `➕ Create map` and `📥 Import`), each icon inside a
    `span.icon[aria-hidden="true"]`.
  - Full suite: **321 passed**, coverage **97.48%** (gate 90%).
    `node --check` OK for `editor.js` and `maps.js`.
  - Live server restarted (pid 257098).
