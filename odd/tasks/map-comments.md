# Map comments (brief reminders per mind map)

## Objective

Let each mind map carry a short list of comments/reminders shown in a compact
panel on the right side of the editor. Every comment stores a description plus
the moment it was created (date and time), and comments travel with map export
and import.

## Why

The user wants a quick reminder attached to the map itself: write a brief note,
see when it was added, and get it back when the map is reloaded or moved to
another instance through export/import.

## Scope

- New `MapComment` model/table (`map_comments`) linked to `MindMap` with cascade
  delete.
- Service/API operations: list comments with a map, add a comment (non-empty
  description, max 500 characters), delete a comment from its map.
- Comments are part of `serialize_map`, so the editor gets them on load and
  after every mutation.
- Editor right sidebar gets a compact **Comments** section: textarea, Add
  button, newest-first list, description, localized date/time, and delete
  button. Works in light/dark and narrow layouts.
- JSON export includes comments (`description`, `created_at`) and import
  restores them with their original timestamps.
- OPML export embeds comments under `<head><comments>` and import restores
  them; other OPML tools can ignore the extra head block.
- Existing keyboard shortcuts (Tab/Enter/Delete/Ctrl+Z) must not fire while the
  user is typing in the comments field.
- Docs: README feature table and this task document.

## Out of scope

- Editing a comment after creation (delete and add a new one instead).
- Per-node comments (the existing node `note` stays separate).
- Notifications, reminders/alarms or background alerts.

## Constraints

- Keep all existing uncommitted map-management, strike, outline and grid
  changes intact.
- No commit, push or PR unless explicitly requested.
- Works on SQLite and MySQL: a new table is created by `db.create_all()`; no
  destructive migration of existing tables.
- Timestamps are stored as naive UTC like the rest of the models and rendered
  in the browser's local timezone.
- TDD mode: enabled, inherited from `odd/tasks/mindmap-clone.md`.
- Test runner: `.venv/bin/python -m pytest`.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | Add RED tests for model/service/API comments and JSON/OPML round-trip | delegated direct |
| T2 | Implement `MapComment`, service operations, API routes and export/import serialization | delegated direct |
| T3 | Add the right-side Comments panel in the editor (add, list, timestamp, delete) and keyboard guard | delegated direct |
| T4 | Update README, verify full suite, syntax checks and live server smoke | delegated direct |

## Acceptance criteria

- Reloading a map shows its saved comments with description and date/time.
- Comments belong to one map only; deleting the map deletes its comments.
- Adding a blank comment is rejected; deleting a comment removes only that
  comment.
- Exporting a map to JSON or OPML and importing it back preserves every
  comment and its timestamp.
- The comments panel sits on the right side of the editor, stays compact on a
  narrow viewport and follows the dark theme.
- Keyboard shortcuts do not delete/select nodes while typing a comment.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: feature requested by the user; exploration identified the
  right-side toolbar, `MindMap`/`Node` models, `serialize_map`, JSON/OPML
  export/import and editor keyboard handler. Implementation pending.
- 2026-12-26: TDD RED observed before implementation:
  - `tests/test_comments.py` failed collection with
    `ImportError: cannot import name 'MapComment' from 'app.models'`.
  - `tests/ui/test_comments.py`: 4 failed (comment endpoints returned 404 and
    the Comments panel did not exist).
- 2026-12-26: implementation completed:
  - `app/models.py`: `MapComment` (`map_comments`) + `MindMap.comments`
    relationship (cascade delete-orphan, passive deletes, selectin).
  - `app/services.py`: `get_comment`, `list_comments` (newest first),
    `add_comment` (trim, non-empty, max 500), `delete_comment`;
    `serialize_map` and `tree_from_nodes` include comments; OPML export writes
    `<head><comments><comment description created_at/></comments>` and
    `parse_opml` reads it; `import_map` restores comments with ISO timestamp
    parsing (aware -> naive UTC, fallback `utcnow()`, malformed entries
    skipped).
  - `app/api.py`: `GET/POST /api/maps/<id>/comments` and
    `DELETE /api/maps/<id>/comments/<comment_id>`.
  - `app/templates/editor.html`, `app/static/js/editor.js`,
    `app/static/css/app.css`: right-side Comments panel (textarea, Add,
    newest-first list, localized date/time, Delete), `state.comments` synced
    from server payloads, keyboard guard for input/textarea/select/
    contenteditable targets.
  - `README.md`: Map comments feature row and comment API rows.
  - Tests: `tests/test_comments.py` (30 tests) and
    `tests/ui/test_comments.py` (4 tests).
- 2026-12-26: verification evidence:
  - `.venv/bin/python -m pytest --no-cov tests/test_comments.py` -> 30 passed.
  - `.venv/bin/python -m pytest --no-cov tests/ui/test_comments.py` -> 4 passed.
  - `node --check app/static/js/editor.js` -> OK.
  - `node --check app/static/js/maps.js` -> OK.
  - `.venv/bin/python -m pytest` -> **284 passed**, coverage **97.27%**
    (gate 90%; baseline was 250 passed / 97.26%).
- 2026-12-26: live server on port 5000 was left untouched; it still needs a
  restart by the parent to pick up the new routes and static assets.
- 2026-12-26: parent verification: live server restarted (pid 222982) and
  the feature exercised against the live database: create -> list -> delete a
  comment on map 3 (the smoke-test comment was removed afterwards), and the
  comments panel markup (`#comments-section`, `#comment-input`,
  `#btn-add-comment`, `#comment-list`) is served in the editor page.
