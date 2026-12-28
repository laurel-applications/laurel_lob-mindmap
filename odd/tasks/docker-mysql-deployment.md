# Docker deployment against a remote MySQL

## Objective

Ship a container image for the application:

- the container serves the app on **port 80**;
- the database connection is built from the environment keys
  `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (plus an optional
  `DB_PORT`);
- **no credential value is ever written into the repository** (no password in
  the Dockerfile, no password in the compose file, no password in the code);
- the database starts **empty**: the container creates the schema and
  nothing else; the data is seeded **manually** with a SQL script that ships
  with the repository.

## Why

The user wants to deploy the mind map app with Docker against a remote
MySQL (`tomanotas`), with the credentials passed through environment
variables only, and with the seed data applied by hand.

## Scope

### Configuration (`app/config.py`)

- `DATABASE_URL` keeps the highest priority (explicit override).
- Otherwise, when `DB_HOST` is set, build the URL from the environment:
  `mysql+pymysql://<user>:<password>@<host>:<port>/<db>?charset=utf8mb4`
  - `DB_PORT` defaults to `3306`, `DB_CHARSET` defaults to `utf8mb4`.
  - The user and the password are URL-encoded (`urllib.parse.quote_plus`),
    so special characters cannot break the URL.
  - A missing `DB_USER` means no credentials in the URL.
  - A missing `DB_NAME` falls back to `mindmap`.
- Without `DB_HOST` and without `DATABASE_URL` the app keeps using the
  local SQLite file (today's behaviour).
- The app reads a local `.env` file (already in `.gitignore`) with
  `python-dotenv`, without overriding variables that are already exported.
- No credential value is hardcoded anywhere.

### Container (`Dockerfile`, `docker/`)

- `python:3.13-slim` base, `PYTHONDONTWRITEBYTECODE`, `PYTHONUNBUFFERED`.
- Install `requirements.txt` (add `gunicorn`; `PyMySQL` is already there, so
  no compiler is needed).
- Non-root user; port 80 needs the `cap_net_bind_service` capability
  (`setcap` with `libcap2-bin`), so the container does not need to run as
  root.
- `EXPOSE 80`; gunicorn binds `0.0.0.0:80` and serves `wsgi:app`.
- `HEALTHCHECK` against a public static file (`/static/css/app.css`), since
  the instance may ask for a password.
- `ENV SEED_ON_START=0`: the container never seeds on its own.
- `docker/entrypoint.sh` waits for the database and then executes the
  command; `docker/wait_for_db.py` retries the connection for a bounded time
  and **never prints the password** (the URL is masked).
- `.dockerignore`: no `.venv`, `.git`, `*.db`, `.env`, caches.

### Schema and manual seed

- `sql/seed.sql`: the schema (`CREATE TABLE IF NOT EXISTS`) plus the bundled
  *Mi vida* map (the map row and its nodes, with their positions and
  metadata), UTF-8 (`utf8mb4`), ready for `mysql ... < sql/seed.sql`.
- `scripts/generate_seed_sql.py`: generates that file from the application
  itself (the SQLAlchemy models for the DDL and the real importer for the
  data), so the script can never drift from the schema. Running it rewrites
  `sql/seed.sql`.
- The schema is also created by the application itself (`create_all()` runs
  when the app is created), so the container only needs the seed script.

### `wsgi.py`

- The automatic seed (`seed_mi_vida_if_empty`) only runs when
  `SEED_ON_START` is not `0`/`false`/`no`. The default stays enabled (today's
  local behaviour), and the image sets it to `0`.

### Files around it

- `.env.example`: the new keys (`DB_HOST`, `DB_NAME`, `DB_USER`,
  `DB_PASSWORD`, `DB_PORT`) with empty values and a comment saying the real
  values never go into the repository.
- `docker-compose.yml`: the service reads `env_file: .env`, publishes
  `8080:80`, and holds **no** inline values.
- `README.md`: a "Docker" section (build, run, the environment keys, the
  manual seed, the optional `APP_PASSWORD`).
- `tests/test_config.py`: the new URL building (priority, encoding of
  special characters, defaults, SQLite fallback).

## Out of scope

- Running the container or applying the seed against the real database
  (the user does that by hand).
- Any CI, TLS termination or reverse proxy.
- Baking the credentials into the image.

## Constraints

- **Never write the credential values into the repository.** The password
  stays in the environment (or in a local `.env` that is gitignored).
- Keep every existing uncommitted change intact (map management, strike,
  outline, grid, map comments, import positions, comments drawer, duplicate,
  icons, node placement). Do not revert, commit, push or touch unrelated
  work.
- TDD mode: enabled (inherited from `odd/tasks/mindmap-clone.md`): failing
  tests first, then the implementation.
- Test runner: `.venv/bin/python -m pytest`. Baseline: 338 passed, 97.67%.
- Do not restart or kill the live server on port 5000: the parent does it.
- Do not connect to the remote database from the tests.
- UI copy and code comments in English.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | RED tests for the environment driven database URL | delegated direct |
| T2 | `app/config.py`: DB_* keys, URL encoding, `.env` loading | delegated direct |
| T3 | `wsgi.py`: `SEED_ON_START` gate | delegated direct |
| T4 | `Dockerfile`, `docker/entrypoint.sh`, `docker/wait_for_db.py`, `.dockerignore`, `requirements.txt` | delegated direct |
| T5 | `scripts/generate_seed_sql.py` + generated `sql/seed.sql` | delegated direct |
| T6 | `.env.example`, `docker-compose.yml`, README | delegated direct |
| T7 | Full suite, generator run, image build check, evidence in this document | delegated direct |

## Acceptance criteria

- With `DB_HOST`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` in the environment,
  the application talks to that MySQL server; with a password containing
  `@`, `:` or `/` the connection still works (the URL is encoded).
- `DATABASE_URL` still wins over the `DB_*` keys, and without any of them
  the app keeps using the local SQLite file.
- The image serves the application on port 80 and `docker run` with the four
  environment keys reaches the database.
- The container never seeds: the database stays empty until the user applies
  `sql/seed.sql` by hand.
- `sql/seed.sql` creates the three tables and inserts the *Mi vida* map with
  its nodes and positions.
- No credential value appears anywhere in the repository.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
.venv/bin/python -m pytest
.venv/bin/python scripts/generate_seed_sql.py
```

## Progress

- 2026-12-26: requested by the user. Implementation pending.
- 2026-12-28: the deployment was built and validated against a real MySQL
  8.4 container, and two defects were found and fixed:
  - **CrashLoopBackOff on a fresh database.** The gunicorn workers loaded
    the application at the same time and each of them ran `create_all()`
    (DDL) at the same time. MySQL refuses that with the error 1684
    ("Table 'mindmaps'.'nodes' was skipped since its definition is being
    modified by concurrent DDL statement") and the worker never boots.
    Reproduced locally and fixed by two changes: the application **never
    migrates the database on its own** (the migration is a deliberate
    command: `flask create-schema` or `docker/create_schema.py`), and the
    migration itself retries when it meets the concurrent DDL error.
  - **Errors disappeared without a trace.** Every error is now mapped
    globally: the traceback goes to the log with an id, the API answers
    with JSON (`error`, `status`, `id`) and the pages answer with an error
    page that shows the same id.
- 2026-12-28: verification against a real MySQL 8.4 container:
  - the image builds and the container starts **healthy** against an empty
    database (no DDL at boot, so no crash);
  - a request without the tables answers 500 and the log shows
    `ERROR app: Unhandled error [985e1f4b] on GET /: (pymysql.err.ProgrammingError)
    (1146, "Table 'mindmaps.mind_maps' doesn't exist")` with the traceback;
  - `docker run ... python docker/create_schema.py` -> "the schema of the
    database is ready", and the index answers 200;
  - `mysql ... < sql/seed.sql` applies the *Mi vida* map (1 map, 47 nodes,
    utf8mb4) and the index served from MySQL shows `Mi vida · 47 nodes`.
