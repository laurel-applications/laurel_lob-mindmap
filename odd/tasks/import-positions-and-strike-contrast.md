# Import position fidelity + selection / strike contrast

## Objective

1. Export and import must carry the **full placement detail** of every node
   (absolute position, pinned flag, side and vertical offset), so an imported
   map looks exactly like the exported one.
2. The selected node must stand out a little more, and the struck-through
   nodes must recede instead of shouting.

## Why

The user reported that importing a map loses the detail of the node
positions: the JSON export carried `pos_x`/`pos_y` but not the `pinned` flag
(and not `side`/`y_offset`), and the OPML export carried no position at all.
An imported node that is not pinned is re-laid-out by the automatic layout, so
the arrangement moves.

On the visual side, the blue selection outline is too thin next to the
struck-through labels, which keep the same weight as the rest of the map.

## Scope

- `app/services.py`
  - `tree_from_nodes`: add `pinned`, `side` and `y_offset` to every node.
  - `_build_node_tree`: read `side` and `y_offset` (and keep `pinned`).
  - `_outline` (OPML export): add `_posX`, `_posY`, `_pinned`, `_side`,
    `_yOffset` attributes.
  - `_outline_to_dict` (OPML import): parse those attributes back with safe
    numeric fallbacks.
- `app/static/js/editor.js`: `buildTree()` keeps `side` and `y_offset` so
  undo/redo does not lose them.
- `app/static/css/app.css`
  - Selection outline: slightly stronger (`stroke-width` 2 -> 2.6).
  - Struck nodes: the label dims (`opacity` 0.62) and the line-through is
    thinner, so a finished node recedes while the selection stays loud.
- Tests: services/API round-trip for JSON and OPML, UI tests for the two
  visual rules.
- Docs: README wording for the import fidelity.

## Out of scope

- Editing the imported arrangement after the import.
- Changing the automatic layout algorithm.
- Any change to the node metadata carried by OPML (notes, tasks) beyond
  positions.

## Constraints

- Keep every existing uncommitted change (map management, strike, outline,
  grid, map comments) intact. Do not revert, commit, push or touch unrelated
  work.
- TDD mode: enabled (inherited from `odd/tasks/mindmap-clone.md`).
  Write and observe the RED tests before implementing.
- Test runner: `.venv/bin/python -m pytest`.
- Do not restart or kill the live server on port 5000: the parent does it.
- OPML stays compatible with other tools: the extra attributes use the same
  underscore convention already used (`_color`, `_textColor`, `_collapsed`).

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | RED tests for JSON/OPML position fidelity and the two visual rules | delegated direct |
| T2 | Export/import position detail (JSON + OPML) and `buildTree()` fidelity | delegated direct |
| T3 | CSS: stronger selection outline, dimmer struck nodes | delegated direct |
| T4 | README wording, full suite, syntax checks, evidence in this document | delegated direct |

## Acceptance criteria

- A map exported to JSON and imported back keeps every node at the same
  absolute position, with the same pinned flag, side and vertical offset.
- The same holds for the OPML export/import round trip.
- An OPML file from another tool (no position attributes) still imports with
  the automatic layout.
- The selection outline is visibly stronger than before (stroke width 2.6).
- A struck-through node keeps its line-through but is dimmed, and it stays
  dimmed after a reload.
- Undo/redo keeps the side and vertical offset of every node.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: requested by the user right after the map-comments feature.
  Baseline: 284 tests passing, coverage 97.27%. Implementation pending.
- 2026-12-26: TDD RED observed before implementing:
  - `.venv/bin/python -m pytest --no-cov tests/test_services.py tests/test_api.py`
    -> **10 failed, 117 passed**.
    - `test_the_json_export_carries_the_placement_of_every_node` ->
      `KeyError: 'pinned'`.
    - `test_the_json_round_trip_keeps_the_placement_of_every_node` ->
      `assert False is True` (the imported node was not pinned).
    - `test_the_opml_export_carries_the_placement_of_every_node` -> the
      exported XML carried no `_posX`/`_posY`/`_pinned`/`_side`/`_yOffset`.
    - `test_the_opml_round_trip_keeps_the_placement_of_every_node` ->
      `assert (0.0, 0.0) == (-260.0, 48.0)`.
    - `test_an_opml_with_malformed_positions_falls_back_to_zero` and
      `test_a_json_import_with_malformed_positions_falls_back_to_zero` ->
      the malformed numbers were not read safely.
    - The API twins of the four export/import tests failed the same way.
    - `test_an_opml_without_positions_still_imports_with_the_automatic_layout`
      already passed: that behaviour had to survive the change.
  - `.venv/bin/python -m pytest --no-cov tests/ui/test_editor.py` (with the
    stylesheet temporarily reverted) -> **3 failed, 41 passed**:
    `assert 2 >= 2.5` (selection outline), `assert 1 < 1` (the label of a
    struck node was not dimmed) and `assert 2 >= 2.5` again on the outline
    of a checked and selected node.
- 2026-12-26: implementation completed:
  - `app/services.py`
    - `tree_from_nodes`: every node now carries `pinned`, `side` and
      `y_offset` next to `pos_x`/`pos_y`.
    - `_build_node_tree`: reads `side` and `y_offset` next to the `pinned`
      flag it already read.
    - `_outline` (OPML export): writes `_posX`, `_posY`, `_pinned`
      (`"true"`/`"false"`), `_side` and `_yOffset`.
    - `_outline_to_dict` (OPML import): reads those attributes back.
    - New helpers `_number()` and `_side_number()`: a missing or malformed
      number falls back to `0.0` (or `0` for the side), so an OPML of
      another tool imports exactly as before, with the automatic layout.
  - `app/static/js/editor.js`: `buildTree()` keeps `side` and `y_offset`,
    so undo/redo does not lose them; the selection rectangle is created
    with the new `stroke-width` of `2.6`.
  - `app/static/css/app.css`: the selection outline goes from `2` to `2.6`;
    a struck node keeps its line-through but the label dims
    (`opacity: 0.62`, `text-decoration-thickness: 1.5px`). The opaque pill
    and the selection outline are untouched, and the round `+` button keeps
    its full contrast.
  - `README.md`: the Import/Export row states that an exported map keeps
    the exact node placement on import.
  - Tests: 7 new in `tests/test_services.py`, 4 new in `tests/test_api.py`
    and 3 new in `tests/ui/test_editor.py` (14 in total).
- 2026-12-26: verification evidence:
  - `.venv/bin/python -m pytest --no-cov tests/test_services.py tests/test_api.py`
    -> **127 passed**.
  - `.venv/bin/python -m pytest --no-cov tests/ui/test_editor.py`
    -> **44 passed**.
  - `node --check app/static/js/editor.js` -> OK.
  - `node --check app/static/js/maps.js` -> OK.
  - `.venv/bin/python -m pytest` -> **298 passed**, coverage **97.42%**
    (gate 90%; baseline was 284 passed / 97.27%).
  - Round trip of the bundled `Mi vida` map (47 nodes) against a scratch
    database: JSON export/import and OPML export/import both give
    **0 placement differences and 0 on-screen layout differences**. The same
    round trip with the old export (no `pinned`) moved **46 of 47 nodes**.
  - The live server on port 5000 was left untouched; it still needs a
    restart by the parent to pick up the new export format and stylesheet.
- 2026-12-26: parent verification (independent run + live server):
  - `.venv/bin/python -m pytest` -> **298 passed**, coverage **97.42%**
    (gate 90%). `node --check` OK for `editor.js` and `maps.js`.
  - Live server restarted (pid 222982, `HOST=0.0.0.0 PORT=5000`) so the new
    templates, routes, stylesheet and export format are served.
  - Live API check against map 3: the JSON export carries
    `pos_x`/`pos_y`/`pinned`/`side`/`y_offset` per node and the `comments`
    list; the round trip (export -> import) produced **0 placement
    differences across 45 nodes**. The temporary imported map was deleted.
  - Live check of the comments endpoints: create -> list -> delete on map 3
    worked (the smoke-test comment was removed afterwards).
  - Known state: map 4 ("Mi vida 2025") was imported by the user at 03:18
    with the server still running the pre-fix code, so its 45 nodes keep the
    old drift. A fresh import with the fixed code reproduces map 3 exactly.

