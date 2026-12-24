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
| Branch colours | Assigned automatically from a hue palette (`app/colors.py`) | The user must never pick connector colours by hand |
| Rendering | Keyed SVG elements reused across updates | Rebuilding the DOM per frame was the main source of lag |
| Mutations | One request each; the endpoint returns the whole map | Removes the second round trip the old client needed |
| Feel | Optimistic UI for add/delete/collapse | The canvas reacts before the server answers |
| Input | Pointer events with pinch zoom | The tool has to work on a tablet |
| SQLite | WAL journal + `synchronous=NORMAL` | The default journal fsyncs ~85 ms per commit on a network disk |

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
- [x] Route: delegated writer (6+ non-trivial files) → **implemented inline after the delegated
      worker was cancelled; parent wrote the files directly**
- [x] `pyproject.toml` (pytest/coverage config), `requirements.txt`, `.gitignore`,
      `.env.example`
- [x] `app/config.py` - env-driven config, SQLite default, MySQL URL support
- [x] `app/extensions.py` - shared `db` object + SQLite foreign-key pragma
- [x] `app/models.py` - `MindMap`, `Node` typed models with cascades
- [x] `app/__init__.py` - `create_app()` factory
- [x] `tests/conftest.py`, `tests/test_config.py`, `tests/test_models.py`

### T2 - Business logic, API and layout
- [x] Route: inline (parent writer, part of the same continuous implementation)
- [x] `app/layout.py` - pure layout functions
- [x] `app/services.py` - map/node services, import/export, tree replacement
- [x] `app/api.py` - JSON blueprint
- [x] `app/views.py` - page routes
- [x] `wsgi.py` - entrypoint
- [x] `tests/test_layout.py`, `tests/test_services.py`, `tests/test_api.py`,
      `tests/test_pages.py`

### T3 - Editor UI
- [x] Route: inline (parent writer)
- [x] `app/templates/base.html`, `index.html`, `editor.html`, `missing.html`
- [x] `app/static/css/app.css` - white canvas theme
- [x] `app/static/js/editor.js` - pan/zoom, render, edit, drag, reparent,
      collapse, undo/redo, export
- [x] Static asset serving verified through the app factory test client

### T4 - Verification and close-out
- [x] Route: inline (parent verification)
- [x] Full suite green with coverage >= 90%
- [x] App boots; smoke-test API endpoints over HTTP
- [x] README with local + MySQL setup instructions

## Progress

- 2026-12-21: feature document created; environment prepared (Python 3.14.6
  venv, Flask 3.1.3, SQLAlchemy 2.1.10, PyMySQL 1.2.4, pytest 9.2.0,
  pytest-cov 7.1.0). RDD (receipt-driven development) is `off` by global
  decision, so no native review candidates are created for these work units.
- 2026-12-21: implementation completed in one continuous pass (the delegated
  writer was cancelled mid-flight, so the parent implemented T1-T3 directly).
  Layout bug found and fixed during the first test run: inner nodes were not
  centred on their subtree block, and the first root was not anchored at the
  origin. Both fixed in `app/layout.py`.
- 2026-12-21: feature closed. Five work-unit commits on `main`
  (`feat/mindmap-editor` points at the same commit).

## Iteration 2 - fluidity, automatic colours, LAN access

Requested after the first delivery: "iterate a few more times so it feels
smoother", "the connection colours are random, I don't want to set them by
hand" and "it feels slow", plus running it on a LAN port for tablet testing.

- [x] **Automatic branch colours.** `app/colors.py` derives a pastel fill and a
      matching saturated connector colour from a hue palette seeded by the
      node id. A node's connector always shares its hue; changing a fill by
      hand re-derives the line colour. The manual line picker was removed.
- [x] **Keyed rendering.** SVG elements are stored per node id and updated in
      place; the canvas is no longer emptied and rebuilt on every change.
- [x] **One request per change.** Node endpoints now answer with the whole map
      (nodes + layout), so the client never issues a follow-up GET.
- [x] **Optimistic UI.** Add / delete / collapse update the canvas at once;
      the server response reconciles the state.
- [x] **Pointer events.** Mouse, touch and pinch; `touch-action: none` on the
      canvas; larger toolbar targets.
- [x] **SQLite in WAL mode.** `PRAGMA journal_mode=WAL` +
      `synchronous=NORMAL`: commits went from ~85 ms to ~0.3 ms on this host.
- [x] **Bug caught by the browser test.** The rewrite dropped the `data-id`
      attribute on the node group, so `parseInt(null)` produced `NaN` and
      selection, dragging and inline editing were all dead. Found with a
      headless Chromium probe, not by the Python tests.
- [x] **LAN access.** The server binds `0.0.0.0` so the tablet can reach it
      at `http://192.168.20.30:5000` (also over Tailscale).

### Measured (headless Chromium, CDP Performance metrics, 43 nodes, 120 drag moves)

| Metric | Before | After |
| --- | --- | --- |
| CPU per drag move | 29.6 ms | **12.0 ms** (2.5x cheaper) |
| Layout time for the drag | 554 ms | **69 ms** (8x cheaper) |
| Style recalc for the drag | 645 ms | **330 ms** |
| POST add node (network disk) | 110 ms | **39 ms** (WAL) |
| Add node perceived latency | 241 ms | **~10 ms** (optimistic) |
| DOM rebuilt on update | yes | **no** (probe attribute survives) |

## Iteration 3 - dark mode, toolbar on the right, free placement

Requested: "add dark mode", "improve the options on the left and put them on
the right", "let me move the nodes wherever I want", plus "make sure that at
every level of the nodes the connection line moves in real time while
dragging".

- [x] **Dark mode.** Theme variables with a `[data-theme="dark"]` block, a
      toolbar toggle and `localStorage` persistence. Applied before the first
      paint (inline script in the base template) so it never flashes. Node
      colours travel as CSS variables and the dark theme re-mixes them, so a
      pastel card becomes a deep tinted card.
- [x] **Toolbar on the right**, regrouped into sections: Add, Colour (a
      ten-swatch palette plus a custom picker), Layout, View, History,
      Export. Bigger touch targets.
- [x] **Free placement.** `nodes.pinned` + absolute coordinates. The tidy
      tree stays the *relative* layout; a dragged node is pinned at the
      absolute spot it was dropped on, everything else follows its parent.
      `Auto-arrange` releases every pin and restores the automatic layout.
- [x] **Schema migration.** `app/migrations.py` adds the new column to an
      existing database with `ALTER TABLE` (SQLite and MySQL).
- [x] **Real-time connectors at every level.** While a branch is dragged, the
      connector of every node in that branch is recomputed on each frame.

### Verified in a headless browser

| Check | Result |
| --- | --- |
| Connectors of a dragged branch that move per frame | **14 of 14** |
| Dragged node pinned after the drag | yes |
| Position kept after a reload | yes (89, 55 -> 89, 55) |
| Theme toggle | attribute, label and `localStorage` all flip |
| Theme kept after a reload | yes |
| Node fill resolved in dark mode | dark tinted colour, not white |
| CPU per drag move (10 nodes) | **3.7 ms** |
| Add node perceived latency | **5 ms** |

## Iteration 4 - restructuring the tree from the left

Requested: "add support to structure the tree if it moves to the left, only
for the second level of nodes".

- [x] **Flip gesture.** Dragging a node to the left of its parent (more than
      24 px) restructures the tree: the dragged node becomes the new root and
      its old parent becomes its child, keeping its own branches.
- [x] **Second level only.** The server refuses to flip the root or any node
      below the second level (`400`), and the client only arms the gesture for
      direct children of the root.
- [x] **Feedback.** While the gesture is armed, the parent is highlighted with
      a dashed accent outline and the status bar says
      "Release to make *branch* the root".
- [x] New endpoint `POST /api/nodes/<id>/flip`, service `services.flip_node`.

### Verified in a headless browser

| Check | Result |
| --- | --- |
| Hint shown while dragging to the left | yes |
| Parent highlighted | yes |
| Dragged node becomes the root | yes |
| Old root becomes its child, branches kept | yes |
| Third level node dragged left | **no flip**, it is pinned instead |

## Iteration 5 - balanced mind map with branches on both sides

Reported: "when it goes from the right side to the left side it organises
badly, the arrange button organises well but on both sides, right and left,
not only to the right, according to which way the child node leans, and
organise the whole tree well".

- [x] **Balanced layout.** The central topic is now in the middle of the
      canvas and its branches spread to **both** sides, balanced by subtree
      weight. The left side is mirrored.
- [x] **Side memory.** `nodes.side` (-1 / 0 / +1) stores the side of every
      branch, so a branch moved to the left stays there and `Auto-arrange`
      keeps that choice while tidying the rest.
- [x] **Lean rule.** A branch with no explicit side follows the way it leans:
      a pinned branch left of the centre belongs to the left side.
- [x] **Crossing the centre moves the branch.** Dragging a branch across the
      centre switches its side and the tree re-balances around it. The status
      bar says "Release to move *branch* to the left side".
- [x] **Make centre.** The old "promote to root" gesture moved to a toolbar
      button, because with a centred topic "left of the centre" now means
      "left branch" (the MindMeister behaviour).

### Verified in a headless browser

| Check | Result |
| --- | --- |
| Branches distributed on both sides | 2 left / 2 right |
| Branch dragged across the centre | moves to the other side, `side` stored |
| Auto-arrange | keeps the chosen sides, tree tidy on both sides |
| Central topic position | (0, 0) |

## Iteration 6 - the "Mi vida" radial specification

The user supplied a full visual specification (free text without boxes, hollow
junction circles, a type scale per level, a colour per branch, 4 branches left
and 3 right, and the complete data with its original typos).

- [x] **Free text rendering.** The boxes are gone: every node is a `<text>`
      with one `<tspan>` per line. The central topic is 19 px bold `#333`,
      main branches 14 px, deeper levels 13 px `#3A3A3A`.
- [x] **Junction circles.** A hollow circle (r 4.5, fill `#FFFFFF`, stroke
      2.5 px in the branch colour) marks every point where a branch splits.
      The central topic has none.
- [x] **Connectors.** Cubic Béziers, 2.5 px, round caps, in the colour of the
      branch. The line is **broken around a branch label** (the label sits
      between the parent and its circle) and a multiline block is reached with
      a short straight line.
- [x] **Branch colours.** The node colour and its connector colour are the
      same tone; a descendant inherits the colour of its main branch.
- [x] **`nodes.y_offset`** places a branch at a preferred height. The layout
      honours it but never lets two branches overlap: a branch that does not
      fit is pushed down until it does.
- [x] **Spec import.** `POST /api/maps/import-spec` reads the radial format
      (`label`, `branches[]` with `side`, `yOffset`, `color`, `children[]`).
      The "Mi vida" map ships in `app/data/mi-vida.json` (44 nodes, typos
      preserved: `freenlance`, `seincible`, `Pedi`, `conexion`, `Ir el
      nevado`, `Cambiar de vivienda,`).
- [x] The multiline block gets its own short horizontal step in the layout.

### Verified in a headless browser

| Check | Result |
| --- | --- |
| Nodes drawn | 44 |
| Junction circles | 11 (every split point, none on the central topic) |
| Connectors | 43 |
| Overlapping labels | none |

## Iteration 7 - UI tests and a heavier stroke

Requested: "do UI tests" and "I do not really like it, it is very thin".

- [x] **18 UI tests** in `tests/ui/` driving a real Chromium (Playwright)
      against a real server: drawing, gestures, chrome and exports. They skip
      themselves when Playwright is not installed.
- [x] **More body**: connectors 2.5 -> 3.2 px, junction circles r 4.5 -> 5.5
      with a 3 px stroke, central topic 20 px, main branches 15 px and weight
      600, deeper levels 13.5 px.
- [x] **Grab area**: an invisible rectangle covers the label, so a node can be
      grabbed anywhere on its text and not only on the glyphs.

### Bugs the UI tests found (all invisible to the unit tests)

1. **The double click never renamed a node.** Inside an SVG the mouse down and
   the mouse up land on different elements, so the browser never synthesises
   the click. The double click is now detected on the pointer down.
2. **The pointer capture broke the click.** Capturing the pointer on pointer
   down retargeted the mouse up to the canvas. The capture is now taken only
   once the node really moves, and released before the mouse up.
3. **The editor closed itself.** The mouse down stole the focus from the input
   and the blur closed it. The focus is now taken a tick later and the first
   blur is ignored.
4. **A branch that already sat on the left switched sides by itself.** The
   side change is now detected as a crossing of the centre, not as an absolute
   position.
5. **SQLite segfaulted** with an in-memory database: the server threads shared
   one connection. The UI tests use a file database and `busy_timeout` is set.

### Verified

| Check | Result |
| --- | --- |
| UI tests | 18 passed |
| Full suite | 176 passed, coverage 97.41% |

## Verification evidence

- T1/T2/T3/T4: `.venv/bin/python -m pytest` -> **101 passed**, coverage
  **98.51%** on `app/` (gate: `--cov-fail-under=90`). No warnings.
- `node --check app/static/js/editor.js` -> syntax OK (Node v26.4.0).
- Live HTTP smoke test (`wsgi.py` on 127.0.0.1:5099, SQLite file):
  - `POST /api/maps` -> 201 (id=1, node_count=1)
  - `GET /api/maps/1` -> 200 (1 node, 1 position)
  - `POST /api/maps/1/nodes` -> 201 (color `#FFE082`, edge `#EF5350`)
  - layout -> root at `(0, 0)`, child at `(270, 0)`
  - `PATCH /api/nodes/<id>` collapse -> child + grandchild disappear from
    `positions`; expanding restores them
  - `PUT /api/maps/1/tree` -> 200 (tree replaced, title updated)
  - `GET .../export.opml` -> 200 `text/xml`; `GET .../export.json` -> 200
  - `POST /api/maps/import` (OPML) -> 201 (2 nodes)
  - `DELETE /api/maps/1` -> 200
  - `GET /` -> 200, `GET /static/css/app.css` -> 200, `GET /static/js/editor.js` -> 200
- Not verified on this host: a live MySQL server (no server available). The
  MySQL path is covered by config tests only - `DATABASE_URL` is accepted
  verbatim and the schema uses portable column types.

## Next step

Open `http://127.0.0.1:5000` after ``.venv/bin/python wsgi.py`. Next
increments worth considering: collaboration (Yjs), accounts and share links,
server-side PNG/PDF rendering.

