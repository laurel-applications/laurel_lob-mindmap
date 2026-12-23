# Mind Map (lob-mindmap)

A self-hosted mind map editor in the spirit of MindMeister: build a tree of
ideas on an infinite canvas, colour the nodes **and the connector lines**,
and keep everything in a relational database — SQLite locally, MySQL when you
deploy it.

- **Backend**: Python 3.11+ / Flask 3 / SQLAlchemy 2
- **Frontend**: server-rendered Jinja templates + vanilla JS + inline SVG
  (no build step, no npm, no framework)
- **Storage**: SQLite by default, MySQL through a single `DATABASE_URL`
- **Tests**: pytest with a hard `--cov-fail-under=90` gate (currently 98%)

## Features

| Area | What you get |
| --- | --- |
| Tree editing | Add children and siblings, reparent by dragging a node onto another, delete a branch, collapse/expand subtrees |
| Styling | Per-node fill colour, border and text colour, **per-connector line colour** |
| Canvas | White background, pan, zoom, fit-to-view, optional dot grid |
| Inline editing | Double-click a node to rename it without leaving the canvas |
| Persistence | Every change is written to the database immediately; viewport position is restored on reload |
| Undo/redo | Snapshot based, restores the whole tree through the API |
| Import/Export | Native JSON, OPML (interchange with other mind map tools), PNG export, print to PDF |
| Keyboard | `Tab` child · `Enter` sibling · `Del` delete · `Ctrl+Z`/`Ctrl+Shift+Z` undo/redo · `Ctrl+S` save viewport |

## Quick start (local, SQLite)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

.venv/bin/python wsgi.py          # http://127.0.0.1:5000
```

The database file (`mindmap.db`) is created automatically on first run.

## MySQL (remote deployment)

Nothing changes in the code — point `DATABASE_URL` at MySQL:

```bash
export DATABASE_URL="mysql+pymysql://user:password@host:3306/mindmap?charset=utf8mb4"
.venv/bin/python wsgi.py
```

Create the schema once with any MySQL client (the app creates tables on
startup for a fresh database):

```sql
CREATE DATABASE mindmap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

`PyMySQL` is a pure-Python driver, so no native build is needed on the host.

Copy `.env.example` to `.env` to keep the configuration in a file.

## Running the tests

```bash
.venv/bin/python -m pytest                 # full suite + 90% coverage gate
.venv/bin/python -m pytest --no-cov        # fast inner loop
```

The coverage gate is configured in `pyproject.toml`
(`--cov=app --cov-fail-under=90`); the suite fails if it drops below 90%.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/maps` | List maps |
| `POST` | `/api/maps` | Create a map (with a root node) |
| `GET` | `/api/maps/<id>` | Map, nodes and computed layout |
| `PATCH` | `/api/maps/<id>` | Rename / store the viewport |
| `DELETE` | `/api/maps/<id>` | Delete a map |
| `POST` | `/api/maps/<id>/nodes` | Add a node |
| `PATCH` | `/api/nodes/<id>` | Update text, colours, position, collapse or parent |
| `DELETE` | `/api/nodes/<id>` | Delete a node and its subtree |
| `POST` | `/api/maps/<id>/relayout` | Recompute the automatic layout |
| `PUT` | `/api/maps/<id>/tree` | Replace the whole tree (used by undo/redo) |
| `GET` | `/api/maps/<id>/export.json` | Native JSON export |
| `GET` | `/api/maps/<id>/export.opml` | OPML export |
| `POST` | `/api/maps/import` | Import JSON or OPML |

Example:

```bash
curl -X POST http://127.0.0.1:5000/api/maps -H 'Content-Type: application/json' \
     -d '{"title": "My map"}'
```

## Project layout

```
app/
  __init__.py      application factory
  config.py        env-driven configuration (SQLite default, MySQL ready)
  extensions.py    shared SQLAlchemy object + SQLite foreign-key pragma
  models.py        MindMap and Node models
  layout.py        pure-Python tree layout (server side, unit tested)
  services.py      business logic: maps, nodes, import/export
  api.py           JSON API blueprint
  views.py         HTML page routes
  templates/       Jinja templates
  static/          CSS and the vanilla-JS editor
tests/             pytest suite (models, layout, services, API, pages)
odd/tasks/         feature document with the task breakdown
```

## Design notes

- **Layout lives on the server.** `app/layout.py` is a pure function over a
  flat node list, so it is deterministic and cheap to test; the browser just
  renders the coordinates it receives. Manual drags are stored as `pos_x` /
  `pos_y` offsets on top of the computed position.
- **The tree is the source of truth.** Nodes only store `parent_id`; edges are
  derived, and the connector colour lives on the child node.
- **One schema for two engines.** Only portable column types are used, and
  `ON DELETE CASCADE` is enforced through a SQLite pragma so the behaviour
  matches MySQL.
