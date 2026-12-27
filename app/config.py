"""Runtime configuration for the mind map application.

The database engine is selected by the ``DATABASE_URL`` environment variable so
the exact same code path runs against SQLite locally and MySQL remotely.

``APP_PASSWORD`` locks the instance behind a basic authentication. It is
optional: an empty value (the default) leaves the application open.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{BASE_DIR / 'mindmap.db'}"
DEV_SECRET_KEY = "dev-secret-change-me"


def default_config() -> dict:
    """Build the configuration mapping from the current environment.

    Read at call time (not import time) so tests and WSGI servers can change
    ``DATABASE_URL`` before the app is created.
    """
    return {
        "SECRET_KEY": os.environ.get("FLASK_SECRET_KEY", DEV_SECRET_KEY),
        "SQLALCHEMY_DATABASE_URI": os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JSON_SORT_KEYS": False,
        # Empty means "no password": the instance is open.
        "APP_PASSWORD": os.environ.get("APP_PASSWORD", ""),
    }


def default_database_url() -> str:
    """Return the database URL that would be used right now."""
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
