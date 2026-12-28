# Mind Map (lob-mindmap)

A self-hosted mind map editor in the spirit of MindMeister: build a tree of
ideas on an infinite canvas, colour the nodes **and the connector lines**,
and keep everything in a relational database — SQLite locally, MySQL when you
deploy it.

- **Backend**: Python 3.11+ / Flask 3 / SQLAlchemy 2
- **Frontend**: server-rendered Jinja templates + vanilla JS + inline SVG
  (no build step, no npm, no framework)
- **Storage**: SQLite by default, MySQL through a single `DATABASE_URL`
- **Tests**: pytest with a hard `--cov-fail-under=90` gate (currently 97%)

## Features

| Area | What you get |
| --- | --- |
| Drawing style | **Free text, no boxes**: labels sit next to a hollow junction circle (radius 5.5, 3 px stroke in the branch colour) where a branch splits |
| Typography | Central topic 24 px bold `#333`, main branches 16 px, deeper levels 13 px `#4A4A4A` |
| Connectors | Cubic Béziers, 3.2 px, round caps, in the colour of their branch; every line leaves the junction circle at its own height, so the branches fan out instead of piling up on one point, and every line touching a moving node follows the pointer live |
| No crossed out words | Every label sits on an **opaque pill** the colour of the canvas: the connectors pass under the text, never through it. The label box is measured with the real glyphs (`getBBox`), not with an estimate |
| Node toolbar | A **floating toolbar over the selected node** with the nine actions: IA/Magia, Formato/Estilo, Texto/Tipografía, Imagen, Adjunto, Enlace, Conector/Relación, Comentario/Nota and Más opciones |
| Selection | The selected node gets a **blue rounded outline** and a **round blue `+` button** under it that adds a child. **Select box** (or `Shift + drag` on empty canvas) selects every node inside the rectangle; dragging any selected node moves the whole group together, preserving offsets |
| Group movement | Every selected node keeps its blue outline (the floating toolbar hides without a single active node); the group is pinned where dropped in one bulk save |
| Tasks | Any leaf can become a task with a **due date, a metric and a frequency** (daily, weekly, monthly, once); ticking it off strikes the label through |
| Strike through | Any node can be struck or unstruck from **Más opciones → Tachar / Quitar tachado**; the state survives reloads and task ticks share it |
| Per node extras | A note, a link, an image, an attachment and a cross relation to another node |
| Tree editing | Add children and siblings, reparent by dragging a node onto another, delete a branch, collapse/expand subtrees |
| Balanced first layout | On import the central topic sits in the **middle** and the branches spread to **both sides**, balanced by how heavy each branch is; every node is then pinned so the arrangement is manual from that moment on |
| Two sided branches | Drag a branch across the centre and it changes sides, staying **pinned exactly where you drop it** |
| Free placement | Every new or imported node is **pinned exactly where it lands**. Drag any node and only that node moves; nothing re-balances the rest of the map, and the position survives a reload |
| Adding a node | A new child appears **next to its parent, on the side of the branch it belongs to** (the children of the central topic go to the right, a branch on the left gets its child on the left), a little further than the gap of the layout and **under the children the parent already has**. Adding a node **moves nothing else**: no other node changes its position, its pin or its side, and the node does not jump when the server answers |
| Make centre | Promote the selected branch to be the new central topic |
| Automatic colours | Every node gets a colour and the **connector and the junction circle take it automatically** - never by hand. A new node inherits the colour of its branch |
| Dark mode | Toggle from the toolbar; the choice is saved in `localStorage` and restored after a reload |
| Canvas | White background, pan, zoom, fit-to-view, optional dot grid; the grid preference is saved in `localStorage` and restored after a reload |
| Touch | One finger pans, one finger on a node moves it (or the whole selected group), two fingers pinch to zoom; `Select box` is the touch entry point for marquee selection |
| Inline editing | Double-click a node and the editor opens **exactly over its label**, with the same font, size, colour and alignment; the selected outline keeps the same size it had on click; `Enter` saves and `Escape` cancels |
| Persistence | Every change is written to the database immediately; viewport position is restored on reload |
| Undo/redo | Snapshot based, restores the whole tree through the API, task metadata included |
| Import/Export | Native JSON, OPML (interchange with other mind map tools), PNG export, print to PDF, and the radial spec format. An exported map keeps the **exact node placement** on import: position, pinned flag, side and vertical offset travel with it |
| Map management | Create maps, import an exported JSON or OPML file from the index, rename a map from the list or by clicking the editor title, **duplicate a map** (the copy keeps the tree, the exact placement, the task metadata and the comments, and is titled `<title> (copy)`, `<title> (copy 2)`, ...), and delete maps with confirmation. The actions of every row are **icon-only buttons**: the accessible name travels in the `aria-label` of the button, the `title` keeps the tooltip, and the icons are hidden from assistive technology |
| Map comments | Brief reminders per map, kept in their own **drawer on the right**: open it from the handle on the far right (it shows how many comments the map has) and close it with the `×` button or `Esc`. Every comment shows its description and a localized date/time, and deleting one asks for confirmation. Comments travel with JSON and OPML export/import |
| Keyboard | `Tab` child · `Enter` sibling · `Del` delete · `Ctrl+Z`/`Ctrl+Shift+Z` undo/redo · `Ctrl+S` save viewport · `Esc` cancels the box, disarms `Select box` and closes the comments drawer |

## Quick start (local, SQLite)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

.venv/bin/flask --app wsgi create-schema   # the manual migration
.venv/bin/python wsgi.py                   # http://127.0.0.1:5000
```

The database file (`mindmap.db`) is created by that first command: the
application never migrates a database on its own.

## Accessing it from another device (tablet, phone)

Bind the server to every interface and reach it through the machine's LAN
address:

```bash
HOST=0.0.0.0 PORT=5000 .venv/bin/python wsgi.py
```

Then open `http://<your-lan-ip>:5000` on the other device. Check the address
with `hostname -I` or `ip route get 1.1.1.1`.

> The app has **no authentication by default**: anyone on the same network can
> read and delete your maps. Set `APP_PASSWORD` to lock the instance behind a
> basic authentication (the user is `user`, the password is yours), keep it on
> a trusted WiFi, or put it behind a reverse proxy with basic auth.

```bash
APP_PASSWORD="a strong password" HOST=0.0.0.0 PORT=5000 .venv/bin/python wsgi.py
```

## MySQL (remote deployment)

Nothing changes in the code — point `DATABASE_URL` at MySQL:

```bash
export DATABASE_URL="mysql+pymysql://user:password@host:3306/mindmap?charset=utf8mb4"
.venv/bin/python wsgi.py
```

Or let the application build the URL from the `DB_*` keys (the user and the
password are URL-encoded, so special characters are safe):

| Key | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | — | The whole URL. It wins over every other key. |
| `DB_HOST` | — | The MySQL host. Without it the app stays on SQLite. |
| `DB_NAME` | `mindmap` | The database name. |
| `DB_USER` | — | The user. Without it the URL carries no credentials. |
| `DB_PASSWORD` | — | The password. |
| `DB_PORT` | `3306` | The port. |
| `DB_CHARSET` | `utf8mb4` | The charset of the connection. |

```bash
DB_HOST=host DB_NAME=mindmap DB_USER=user DB_PASSWORD=secret .venv/bin/python wsgi.py
```

Create the schema once with any MySQL client (the app creates tables on
startup for a fresh database):

```sql
CREATE DATABASE mindmap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

`PyMySQL` is a pure-Python driver, so no native build is needed on the host.

Copy `.env.example` to `.env` to keep the configuration in a file: the
application reads it on startup (without overriding the variables that are
already exported).

## Docker

The image serves the application on **port 80** with gunicorn and talks to a
remote MySQL through the environment: `DATABASE_URL` is the key that carries
the whole connection string (`DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
and `DB_PORT` are the alternative). **No credential value is ever written
into the repository**: the compose file reads the keys from a local `.env`
file (git ignores it).

### Build

```bash
docker build -t lob-mindmap:latest .
```

### Run

Copy `.env.example` to `.env` and fill the **database URL** (`DATABASE_URL` is
the key; the `DB_*` keys are only an alternative for the same thing):

```bash
cp .env.example .env
$EDITOR .env
```

```ini
DATABASE_URL=mysql+pymysql://<user>:<password>@<host>:3306/<database>?charset=utf8mb4
```

The password is never written into the repository: it lives in that local
`.env` file (git ignores it) or in the environment of the container.

```bash
docker compose up -d --build
```

The application is published on <http://localhost:8080>.

Without compose the keys travel as environment variables:

```bash
docker run --rm -p 8080:80 \
    -e DATABASE_URL='mysql+pymysql://<user>:<password>@<host>:3306/<database>?charset=utf8mb4' \
    lob-mindmap:latest
```

The `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` and `DB_PORT` keys are
also honoured (the URL is built from them, with the password URL-encoded);
`DATABASE_URL` always wins when it is set.

### The schema and the data

**The schema is migrated by hand.** The application never changes the shape of
the database on its own: a server that runs DDL on every boot is a production
accident waiting to happen (and with several workers it is also a race that
MySQL refuses with the error 1684). The migration is one deliberate command:

```bash
# inside the container
docker run --rm --network <network> \
    -e DATABASE_URL='mysql+pymysql://<user>:<password>@<host>:3306/<database>?charset=utf8mb4' \
    lob-mindmap:latest python docker/create_schema.py

# or from the repository
.venv/bin/flask --app wsgi create-schema
```

The database itself only has to exist:

```sql
CREATE DATABASE mindmap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

The **data is seeded by hand** too: the container never seeds on its own
(`SEED_ON_START=0`), so the database stays empty until the SQL file that
ships with the repository is applied:

```bash
mysql -h your-mysql-host -u your-user -p mindmap < sql/seed.sql
```

That file is generated from the application itself (the schema from the
SQLAlchemy models, the data from the real importer), so it never drifts away
from the code. Regenerate it after a schema change:

```bash
.venv/bin/python scripts/generate_seed_sql.py
```

### Password

`APP_PASSWORD` locks the instance behind a basic authentication (the user is
`user`). Put it in the `.env` file next to the database keys.

### Errors in the logs

Every error is mapped globally and written to the log with its traceback, so
nothing disappears without a trace:

```bash
docker logs -f <container>
```

The API answers with JSON (`error`, `status` and an `id`), the pages answer
with an error page that shows the same `id`: the id is in the log line, so the
error in the browser can be found in the log at once.

### Notes

- The container waits up to 60 seconds for the database before it starts
  (`docker/wait_for_db.py`); the password never reaches the logs.
- It runs as a non-root user: the python binary carries the
  `cap_net_bind_service` capability, which is what lets gunicorn bind port
  80.
- The health check fetches `/static/css/app.css`, a public static file, so
  it also works on an instance behind a password.

## The bundled map

`app/data/mi-vida.json` holds the `Mi vida` map. It is imported automatically
when the database has no maps yet, and on demand:

```bash
.venv/bin/flask --app wsgi seed-mi-vida
```

`SEED_ON_START=0` switches the automatic import off (the container sets it,
so the data is applied by hand with `sql/seed.sql`).

## Running the tests

```bash
.venv/bin/python -m pytest                 # full suite + 90% coverage gate
.venv/bin/python -m pytest --no-cov        # fast inner loop
.venv/bin/python -m pytest tests/ui        # only the browser tests
```

The coverage gate is configured in `pyproject.toml`
(`--cov=app --cov-fail-under=90`); the suite fails if it drops below 90%.

### UI tests

`tests/ui/` drives the editor in a real Chromium against a real server
(werkzeug in a thread), so the gestures and the drawing are checked the way a
user sees them, not through the JSON API:

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest tests/ui
```

They cover the drawing (junction circles, type scale, colours, no overlapping
labels), the gestures (drag, double click to rename, box selection, group
drag, live connectors, side switch, delete), the chrome (dark mode, toolbar
side, manual arrangement, inline editor) and the exports. The tests skip
themselves when Playwright is not installed.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/maps` | List maps |
| `POST` | `/api/maps` | Create a map (with a root node) |
| `GET` | `/api/maps/<id>` | Map, nodes and computed layout |
| `PATCH` | `/api/maps/<id>` | Rename / store the viewport |
| `DELETE` | `/api/maps/<id>` | Delete a map |
| `POST` | `/api/maps/<id>/duplicate` | Duplicate a map (tree, placement and comments) |
| `GET` | `/api/maps/<id>/comments` | List the map comments (newest first) |
| `POST` | `/api/maps/<id>/comments` | Add a comment (1–500 characters) |
| `DELETE` | `/api/maps/<id>/comments/<comment_id>` | Delete a comment |
| `POST` | `/api/maps/<id>/nodes` | Add a node |
| `PATCH` | `/api/nodes/<id>` | Update text, colours, position, collapse or parent |
| `DELETE` | `/api/nodes/<id>` | Delete a node and its subtree |
| `POST` | `/api/maps/<id>/relayout` | Recompute the automatic layout |
| `PUT` | `/api/maps/<id>/tree` | Replace the whole tree (used by undo/redo) |
| `GET` | `/api/maps/<id>/export.json` | Native JSON export |
| `GET` | `/api/maps/<id>/export.opml` | OPML export |
| `POST` | `/api/maps/<id>/ai/suggest` | Ask the AI provider (none configured: `501`) |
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
  models.py        MindMap, Node and MapComment models
  layout.py        pure-Python tree layout (server side, unit tested)
  services.py      business logic: maps, nodes, import/export
  api.py           JSON API blueprint
  views.py         HTML page routes
  templates/       Jinja templates
  static/          CSS and the vanilla-JS editor
docker/            entry point and database wait for the container
scripts/           maintenance scripts (the seed generator)
sql/seed.sql       the manual seed (schema + the bundled map)
tests/             pytest suite (models, layout, services, API, pages)
odd/tasks/         feature document with the task breakdown
```

## Importing a radial specification

`POST /api/maps/import-spec` accepts the radial mind map format used by the
"Mis vida" map shipped in `app/data/mi-vida.json`:

```json
{
  "label": "Mi vida",
  "branches": [
    {
      "label": "Inversiones",
      "side": "left",
      "yOffset": -350,
      "color": "#84CC16",
      "children": [{ "label": "Estudio mercado casas, aptos" }]
    }
  ]
}
```

`side` decides the half of the canvas, `yOffset` the preferred height of the
branch (never allowed to overlap the previous one), `color` the colour of the
branch: every descendant inherits it for its connectors and junction circles.
Load it with:

```bash
curl -X POST http://127.0.0.1:5000/api/maps/import-spec \
     -H 'Content-Type: application/json' \
     --data @app/data/mi-vida.json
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
- **The browser never rebuilds the canvas.** SVG elements are keyed by node id
  and reused; a change updates attributes instead of recreating the DOM. That
  is what makes dragging cheap (measured 12 ms per move against 30 ms for a
  naive full re-render, with 43 nodes).
- **One request per change.** Mutating endpoints answer with the whole map
  (nodes + computed layout), so the client never needs a second round trip.
- **Optimistic UI.** Adding, deleting or collapsing a node updates the canvas
  immediately; the server confirms afterwards.
- **SQLite runs in WAL mode.** The default rollback journal fsyncs several
  times per commit (~85 ms on a network disk); WAL brings it to ~0.3 ms.
- **Manual placement with pinned nodes.** The balanced tree is only the first
  layout: importing a spec pins every node, and every node created afterwards
  is placed once and pinned immediately. Dragging changes only the node the
  user moved (plus any legacy unpinned descendants) and another node never
  re-balances the map. A box selection moves as one translated group and pins
  every member in one bulk request. A new node is **not** placed by the
  automatic layout any more: it lands next to its parent, on the side of the
  branch of that parent, and no other node is written. The automatic layout
  only runs for the first paint of an imported map and for explicit API
  relayout calls; the editor has no `Auto-arrange` button.
- **Restructuring is limited to the second level.** Only a direct child of the
  root may become the new root (`POST /api/nodes/<id>/flip`). Deeper levels
  keep their hierarchy, because inverting them would scramble the map.
- **The layout is a balanced mind map only for the first paint.** The central
  topic is at the origin, its branches are distributed left and right by
  subtree weight, and the left side is mirrored. Every branch stores the side
  it belongs to (`nodes.side`), so a branch dragged across the centre changes
  side but remains pinned at the drop point; the rest of the tree does not
  move on its own.
- **The theme re-tunes the nodes.** Colours travel as CSS variables
  (`--node-fill`, `--node-text`) and the dark theme re-mixes them, so a pastel
  card becomes a deep tinted card instead of a white slab on a dark canvas.

## Debugging

The editor exposes a small handle in the browser console:

```js
mindmap.state     // nodes, positions, selection, viewport
mindmap.drag      // active drag (null when idle)
mindmap.marquee   // active selection rectangle (null when idle)
mindmap.reload()  // refetch the map
```
