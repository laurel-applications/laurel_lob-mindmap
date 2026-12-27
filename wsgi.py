"""WSGI entrypoint.

Run locally with::

    .venv/bin/python wsgi.py

Point a production server at ``wsgi:app``.
"""

from __future__ import annotations

import os

from app import create_app
from app.services import seed_mi_vida_if_empty

app = create_app()

# The bundled map is imported once, when the database is still empty.
with app.app_context():
    seed_mi_vida_if_empty()


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 5000)))
