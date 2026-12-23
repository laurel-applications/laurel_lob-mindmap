# Feature: Mind Map Editor (MindMeister-style clone)

## Objective

Deliver a working web-based mind map editor with a Python/Flask backend and a
server-rendered UI. Persist documents in a relational database: SQLite locally,
MySQL when deployed remotely.

## Problem

No existing tool in this repo. The user wants a functional, deliberately
compact clone of MindMeister's core loop: create a map, grow it as a tree,
style nodes and connectors with color, persist it, and reopen it later.

Explicit requirements from the user:

- Python + Flask
- Web UI
- Relational persistence: SQLite locally, MySQL remotely
- Connector lines carry their own color
- White canvas background
- Remaining feature set is at the implementer's discretion
- Unit tests with >= 90% coverage

## Scope

### In scope

- Map CRUD (create, list, open, rename, delete).
- Tree of nodes: root + children, arbitrary depth, reorder, reparent.
- Per-node styling: fill color, border color, text color.
- Per-connector color (`edge_color` lives on the child node).
- Canvas: pan, zoom, fit-to-view, white background.
- Node interaction: select, inline text edit, drag to reposition, drag onto
  another node to reparent, collapse/expand subtree.
- Undo/redo (client-side snapshots persisted through the API).
- Import/Export: JSON (native), OPML (interchange), PNG (client-side render),
  print-to-PDF (browser).
- Keyboard shortcuts: Tab (add child), Enter (add sibling), Delete,
  Ctrl/Cmd+Z / Ctrl/Cmd+Shift+Z, Ctrl/Cmd+S.

### Out of scope (explicitly deferred)

- Real-time multi-user collaboration (CRDT/WebSocket).
- Accounts, auth, roles, share links, permissions.
- Server-side rendering to image/PDF.
- Presentation mode.
- MindMeister API integration.

### Deliberate constraints

- No frontend build step: server-rendered Jinja templates + vanilla JS + SVG.
- No ORM magic beyond SQLAlchemy 2.0 typed models; schema portable between
  SQLite and MySQL (no dialect-specific column types).
- Pure-Python layout engine so layout is unit-testable server-side; the client
  renders positions it receives.

## Authorized scope

- All source under `app/`, `tests/`, project root config files.
- `git init` on the project directory and local work-unit commits.
- No push, no PR, no remote configured.

## Technical decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Backend | Flask 3.1 + Flask-SQLAlchemy 3.1 | App factory, blueprints, tiny surface |
| ORM | SQLAlchemy 2.1 typed `Mapped[]` models | Portable SQLite/MySQL, explicit schema |
| DB switch | `DATABASE_URL` env var, default `sqlite:///mindmap.db` | Same code path for both engines |
| MySQL driver | PyMySQL (pure Python) | No native build on the target host |
| Frontend | Jinja templates + vanilla JS + inline SVG | Zero build tooling, offline-capable |
| Layout | Server-side pure functions in `app/layout.py` | Deterministic and unit-testable |
| Edges | Derived from `parent_id`; color stored on the child | A tree needs no edge table |
| Manual positions | `pos_x` / `pos_y` offsets on the node | User drag persists over auto-layout |
| Tests | pytest + pytest-cov, gate `--cov-fail-under=90` on `app/` | Enforces the user's coverage requirement |
| TDD mode | Enabled by explicit user request | Runner: `.venv/bin/python -m pytest` |
| Delivery strategy | Local feature branch, work-unit commits, no PR | No remote configured; 400-line PR budget not applicable without a remote |

### Data model

`mind_maps`
: `id`, `title`, `created_at`, `updated_at`, `viewport_x`, `viewport_y`,
  `viewport_zoom`

`nodes`
: `id`, `map_id` (FK cascade), `parent_id` (FK cascade, nullable),
  `text`, `color`, `text_color`, `edge_color`, `pos_x`, `pos_y`, `collapsed`,
  `sort_order`, `created_at`, `updated_at`

### API surface

- `GET /` - map list page
- `GET /maps/<id>` - editor page
- `GET /api/maps` - list maps
- `POST /api/maps` - create map (with root node)
- `GET /api/maps/<id>` - map + nodes + computed layout
- `PATCH /api/maps/<id>` - title / viewport
- `DELETE /api/maps/<id>` - delete map
- `POST /api/maps/<id>/nodes` - create node
- `PATCH /api/nodes/<id>` - update node (text, colors, parent, position, collapsed)
- `DELETE /api/nodes/<id>` - delete node and its subtree
- `POST /api/maps/<id>/relayout` - recompute auto-layout
- `GET /api/maps/<id>/export.json` - native JSON export
- `GET /api/maps/<id>/export.opml` - OPML export
- `POST /api/maps/import` - import JSON or OPML

## Acceptance criteria

- `GET /` returns 200 and lists existing maps.
- `GET /maps/<id>` returns 200 and embeds the editor.
- A map can be created, opened, edited, and reloaded with all changes intact.
- Node fill, border, text and connector colors round-trip through the API.
- Reparenting a node moves its whole subtree.
- Deleting a node deletes its subtree.
- OPML export and import round-trip the tree structure.
- Layout function returns deterministic positions and no NaN/overlap errors.
- `.venv/bin/python -m pytest` passes with coverage >= 90% on `app/`.
- The app boots with `sqlite` and the same code path accepts a MySQL
  `DATABASE_URL`.

## Applicable checks

```bash
.venv/bin/python -m pytest              # full suite + coverage gate (>= 90%)
.venv/bin/python -m pytest --no-cov     # fast inner-loop run
```

## Delivery budget

Forecast total authored size: ~1400-1800 lines (backend ~700, templates/static
~700, tests ~600). This exceeds the ~400-line PR budget, but there is no
remote and no PR in scope, so the budget does not gate delivery here. If a
remote is added later, the work units below are already the natural PR
slices.

## Tasks

### T1 - Foundation, schema and app factory
- [x] Route: delegated writer (6+ non-trivial files)
- [ ] `pyproject.toml` (pytest/coverage config), `requirements.txt`, `.gitignore`,
      `.env.example`
- [ ] `app/config.py` - env-driven config, SQLite default, MySQL URL support
- [ ] `app/extensions.py` - shared `db` object
- [ ] `app/models.py` - `MindMap`, `Node` typed models with cascades
- [ ] `app/__init__.py` - `create_app()` factory
- [ ] `tests/conftest.py`, `tests/test_config.py`, `tests/test_models.py`

### T2 - Business logic, API and layout
- [ ] Route: delegated writer (5+ non-trivial files)
- [ ] `app/layout.py` - pure layout functions
- [ ] `app/services.py` - map/node services, import/export
- [ ] `app/api.py` - JSON blueprint
- [ ] `app/views.py` - page routes
- [ ] `wsgi.py` - entrypoint
- [ ] `tests/test_layout.py`, `tests/test_api_maps.py`, `tests/test_api_nodes.py`,
      `tests/test_export_import.py`, `tests/test_pages.py`

### T3 - Editor UI
- [ ] Route: delegated writer
- [ ] `app/templates/base.html`, `index.html`, `editor.html`
- [ ] `app/static/css/app.css` - white canvas theme
- [ ] `app/static/js/editor.js` - pan/zoom, render, edit, drag, reparent,
      collapse, undo/redo, export
- [ ] Static asset serving verified through the app factory test client

### T4 - Verification and close-out
- [ ] Route: inline (parent verification)
- [ ] Full suite green with coverage >= 90%
- [ ] App boots; smoke-test API endpoints over HTTP
- [ ] README with local + MySQL setup instructions

## Progress

- 2026-12-21: feature document created; environment prepared (Python 3.14.6
  venv, Flask 3.1.3, SQLAlchemy 2.1.10, PyMySQL 1.2.4, pytest 9.2.0,
  pytest-cov 7.1.0). RDD (receipt-driven development) is `off` by global
  decision, so no native review candidates are created for these work units.

## Verification evidence

- T1: pending
- T2: pending
- T3: pending
- T4: pending

## Next step

Run T1 (foundation + schema + app factory).
