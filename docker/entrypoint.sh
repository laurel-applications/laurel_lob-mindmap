#!/bin/sh
# The entry point of the container.
#
# It waits for the database before the application starts and then runs the
# command it was given (gunicorn by default).
#
# The schema is NOT created here: the database is migrated by hand, on
# purpose. Run it when the database still needs its tables:
#
#     docker run --rm --network <network> -e DATABASE_URL=... \
#         lob-mindmap:latest python docker/create_schema.py
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"

python "$HERE/wait_for_db.py"

exec "$@"
