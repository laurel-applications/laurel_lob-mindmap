#!/usr/bin/env python3
"""Wait until the configured database answers.

The container can start before the MySQL server accepts connections, so the
entry point waits for it. The URL is masked in every message: the password
never reaches the logs.

Run it from the root of the repository::

    .venv/bin/python docker/wait_for_db.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    # The script is run from the repository root: the application package
    # lives next to it.
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402

from app.config import default_database_url  # noqa: E402

# How long the container waits for the database before it gives up.
TIMEOUT_SECONDS = 60
# The pause between two attempts.
INTERVAL_SECONDS = 2


def mask_url(url: str) -> str:
    """Hide the credentials of a database URL."""
    parts = urlsplit(url)
    if not parts.username and not parts.password:
        return url
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return f"{parts.scheme}://***:***@{host}{parts.path}"


def hide_secret(message: str, url: str) -> str:
    """Remove the password from a message, encoded or not."""
    parts = urlsplit(url)
    secret = parts.password
    if not secret:
        return message
    for candidate in (secret, quote_plus(secret)):
        if candidate:
            message = message.replace(candidate, "***")
    return message


def try_connect(url: str) -> None:
    """Open a connection and run a trivial query. Raises when it fails."""
    kwargs = {}
    if url.startswith("mysql"):
        # Do not hang for minutes on an unreachable server.
        kwargs["connect_args"] = {"connect_timeout": 5}
    engine = create_engine(url, **kwargs)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def wait_for_db(url: str | None = None, timeout: int = TIMEOUT_SECONDS) -> int:
    """Wait for the database. Returns 0 when it answered, 1 when it did not."""
    url = url or default_database_url()
    masked = mask_url(url)
    deadline = time.monotonic() + timeout
    attempt = 0
    while True:
        attempt += 1
        try:
            try_connect(url)
        except Exception as exc:
            reason = hide_secret(str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__, url)
            remaining = deadline - time.monotonic()
            print(
                f"[wait_for_db] attempt {attempt}: {masked} is not ready ({reason})",
                flush=True,
            )
            if remaining <= 0:
                print(
                    f"[wait_for_db] giving up: {masked} did not answer in {timeout} s",
                    file=sys.stderr,
                    flush=True,
                )
                return 1
            time.sleep(min(INTERVAL_SECONDS, remaining))
        else:
            print(f"[wait_for_db] attempt {attempt}: {masked} is ready", flush=True)
            return 0


if __name__ == "__main__":
    raise SystemExit(wait_for_db())
