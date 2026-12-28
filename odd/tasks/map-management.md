# Feature: Map management from the interface

## Objective

Make importing, deleting and renaming mind maps work from the browser UI, not
only through the JSON API.

## Problem

- `app/templates/index.html` has a Delete form whose action is the create-map
  route; clicking Delete creates a duplicate map instead of deleting it.
- The API already supports `POST /api/maps/import` (exported JSON or OPML) and
  `PATCH /api/maps/<id>` with a `title`, but the UI exposes neither action.
- The editor header title is a static `<div>`, so a map cannot be renamed while
  editing it.

## Scope

### In scope

- A real delete route and fixed Delete button in the map list.
- Import an exported JSON or OPML file from the index page, with visible errors.
- Rename a map from the index page and from the editor header.
- Tests for the page routes, browser import/delete/rename flows, README and this
  task document.

### Out of scope

- New import formats or server-side schema changes.
- Authentication or authorization changes.
- Changes to the existing node editing, strike-through or preference features.

## Constraints

- No frontend build step: Jinja, vanilla JS and existing CSS tokens.
- Keep the existing API contract; the UI uses the existing endpoints.
- Work on the current working tree; no push, no PR. Do not commit.
- Run the full suite and keep coverage at or above 90%.

## TDD

- Mode: enabled, inherited from `odd/tasks/mindmap-clone.md`.
- Test runner: `.venv/bin/python -m pytest`.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | Add page server tests and browser UI tests (RED) for import, delete and rename | delegated direct |
| T2 | Fix delete route/form and add index import + rename UI and JS | delegated direct |
| T3 | Make the editor title editable and persist the new name | delegated direct |
| T4 | Update docs, verify full suite, syntax checks and visual UI | delegated direct |

## Acceptance criteria

- Clicking Delete on a map removes it and its nodes; it never creates a copy.
- Importing an exported JSON file or an OPML file creates a new map and opens
  it; an invalid file shows an error without leaving the page.
- Renaming from the index or the editor updates the persisted title and shows
  the new name after a reload.
- Existing tests stay green and the full coverage gate passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: exploration confirmed the Delete form points to `views.create_map`
  and the UI has no import or rename controls. Task doc created; implementation
  pending.

- 2026-12-26: implemented T1-T4.
  - Delete: added `POST /maps/<id>/delete`, fixed the index form action and removed the stray hidden title; deleted maps and their nodes are gone and missing maps return the 404 page.
  - Import: added the index Import map card (`#import-file`, `#btn-import`, `#import-status`) and `app/static/js/maps.js`; imports exported JSON or OPML through the existing `POST /api/maps/import`, redirects to the new map and shows inline errors.
  - Rename: index rows have Rename buttons wired to `PATCH /api/maps/<id>`; the editor `#map-title` is clickable/keyboard accessible, updates state, header and `document.title`, and failures show in the status bar.
  - Tests: added `tests/ui/test_maps.py` and page-route/static-asset coverage in `tests/test_pages.py`.
  - Verification:
    - `.venv/bin/python -m pytest tests/test_pages.py tests/ui/test_maps.py --no-cov -q` -> 23 passed (after observing RED before implementation).
    - `node --check app/static/js/editor.js` and `node --check app/static/js/maps.js` -> exit 0.
    - `.venv/bin/python -m pytest` -> 250 passed, total coverage 97.26% (gate 90%).
