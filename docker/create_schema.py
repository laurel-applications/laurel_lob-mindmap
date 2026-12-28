#!/usr/bin/env python3
"""Create the schema of the database by hand (the manual migration).

The application never migrates the database on its own: a server that
changes the shape of the database on every boot is a production accident
waiting to happen. This script is the deliberate step that prepares a
database, and it can be run from the container::

    docker run --rm --network <network> \\
        -e DATABASE_URL='mysql+pymysql://...' \\
        lob-mindmap:latest python docker/create_schema.py

or from the repository::

    .venv/bin/python docker/create_schema.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    # The script is run from the repository root: the application package
    # lives next to it.
    sys.path.insert(0, str(ROOT))

from app import create_app, create_schema  # noqa: E402

if __name__ == "__main__":
    application = create_app()
    with application.app_context():
        create_schema(application)
    print("[create_schema] the schema of the database is ready", flush=True)
