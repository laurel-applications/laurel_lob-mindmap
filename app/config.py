"""Runtime configuration for the mind map application.

The database engine is selected by the environment:

- ``DATABASE_URL`` wins: it is the explicit override.
- Otherwise, when ``DB_HOST`` is set, the URL is built from the ``DB_*``
  keys (``DB_NAME``, ``DB_USER``, ``DB_PASSWORD``, ``DB_PORT`` and the
  optional ``DB_CHARSET``).
- Without any of them the application keeps using the local SQLite file.

The credentials are read from the environment and URL-encoded, so a password
with an ``@``, a ``:``, a ``/`` or a space cannot break the URL. No
credential value is ever written in the code.

``APP_PASSWORD`` locks the instance behind a basic authentication. It is
optional: an empty value (the default) leaves the application open.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{BASE_DIR / 'mindmap.db'}"
DEV_SECRET_KEY = "dev-secret-change-me"

# The defaults of the MySQL connection.
DEFAULT_DB_PORT = "3306"
DEFAULT_DB_CHARSET = "utf8mb4"
DEFAULT_DB_NAME = "mindmap"

# The values of ``SEED_ON_START`` that switch the automatic seed off.
SEED_OFF_VALUES = ("0", "false", "no")

# A local .env file holds the configuration of a developer. It is ignored by
# git and it never overrides a variable that is already exported.
load_dotenv(BASE_DIR / ".env")


def default_config() -> dict:
    """Build the configuration mapping from the current environment.

    Read at call time (not import time) so tests and WSGI servers can change
    the environment before the app is created.
    """
    return {
        "SECRET_KEY": os.environ.get("FLASK_SECRET_KEY", DEV_SECRET_KEY),
        "SQLALCHEMY_DATABASE_URI": default_database_url(),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JSON_SORT_KEYS": False,
        # Empty means "no password": the instance is open.
        "APP_PASSWORD": os.environ.get("APP_PASSWORD", ""),
    }


def default_database_url() -> str:
    """Return the database URL that would be used right now.

    ``DATABASE_URL`` has the highest priority. When it is empty and
    ``DB_HOST`` is set, the URL is built from the ``DB_*`` keys. Without
    them the local SQLite file is used.
    """
    explicit = os.environ.get("DATABASE_URL", "").strip()
    if explicit:
        return explicit

    host = os.environ.get("DB_HOST", "").strip()
    if not host:
        return DEFAULT_DATABASE_URL

    user = os.environ.get("DB_USER", "").strip()
    password = os.environ.get("DB_PASSWORD", "")
    # Without a user there are no credentials in the URL.
    credentials = ""
    if user:
        # The credentials are encoded: a password with an "@", a ":", a "/"
        # or a space cannot break the URL.
        credentials = f"{quote_plus(user)}:{quote_plus(password)}@"

    port = os.environ.get("DB_PORT", "").strip() or DEFAULT_DB_PORT
    charset = os.environ.get("DB_CHARSET", "").strip() or DEFAULT_DB_CHARSET
    name = os.environ.get("DB_NAME", "").strip() or DEFAULT_DB_NAME

    return f"mysql+pymysql://{credentials}{host}:{port}/{name}?charset={charset}"


def seed_on_start() -> bool:
    """Whether the bundled map is imported when the application starts.

    The seed runs unless ``SEED_ON_START`` says otherwise (``0``, ``false``
    or ``no``, in any case). The container sets it to ``0``: the database is
    seeded by hand there.
    """
    return os.environ.get("SEED_ON_START", "").strip().lower() not in SEED_OFF_VALUES
