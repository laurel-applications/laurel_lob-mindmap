#!/bin/sh
# The entry point of the container.
#
# It waits for the database before the application starts and then runs the
# command it was given (gunicorn by default).
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"

python "$HERE/wait_for_db.py"

exec "$@"
