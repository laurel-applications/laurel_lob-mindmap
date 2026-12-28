import re
from pathlib import Path

import pytest

from app.config import (
    DEFAULT_DATABASE_URL,
    default_config,
    default_database_url,
    seed_on_start,
)

# Every key that takes part in the database configuration. The tests remove
# them all before they assert the local SQLite fallback.
DATABASE_ENV_KEYS = (
    "DATABASE_URL",
    "DB_HOST",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
    "DB_PORT",
    "DB_CHARSET",
)


@pytest.fixture()
def clean_environment(monkeypatch):
    """Remove every database key from the environment."""
    for key in DATABASE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    return monkeypatch


def test_default_config_uses_sqlite(monkeypatch):
    for key in DATABASE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)

    config = default_config()

    assert config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///")
    assert config["SQLALCHEMY_TRACK_MODIFICATIONS"] is False
    assert config["SECRET_KEY"]
    assert config["JSON_SORT_KEYS"] is False


def test_database_url_read_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://user:pw@localhost:3306/mindmap")

    assert default_config()["SQLALCHEMY_DATABASE_URI"].startswith("mysql+pymysql://")
    assert default_database_url() == "mysql+pymysql://user:pw@localhost:3306/mindmap"


def test_secret_key_read_from_environment(monkeypatch):
    monkeypatch.setenv("FLASK_SECRET_KEY", "super-secret")

    assert default_config()["SECRET_KEY"] == "super-secret"


def test_default_database_url_constant_points_to_project():
    assert DEFAULT_DATABASE_URL.startswith("sqlite:///")
    assert DEFAULT_DATABASE_URL.endswith("mindmap.db")


def test_create_app_uses_configured_database(app):
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite://"
    assert app.config["TESTING"] is True


# --------------------------------------------------------------------------- #
# The environment driven database URL
# --------------------------------------------------------------------------- #
def test_db_keys_build_the_mysql_url(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")
    monkeypatch.setenv("DB_NAME", "mindmap_test")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")

    expected = (
        "mysql+pymysql://test_user:test_password@db.example.test:3306"
        "/mindmap_test?charset=utf8mb4"
    )
    assert default_database_url() == expected
    assert default_config()["SQLALCHEMY_DATABASE_URI"] == expected


def test_special_characters_are_encoded(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")
    monkeypatch.setenv("DB_USER", "test user@host")
    monkeypatch.setenv("DB_PASSWORD", "p@ss:word/with space")

    url = default_database_url()

    assert "test+user%40host" in url
    assert "p%40ss%3Aword%2Fwith+space" in url
    # The raw special characters never reach the URL.
    assert "p@ss:word/with space" not in url


def test_db_port_defaults_to_3306(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")

    assert ":3306/" in default_database_url()


def test_db_port_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")
    monkeypatch.setenv("DB_PORT", "3307")

    assert ":3307/" in default_database_url()


def test_db_name_defaults_to_mindmap(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")

    assert default_database_url().endswith("/mindmap?charset=utf8mb4")


def test_missing_user_gives_a_url_without_credentials(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db.example.test")

    url = default_database_url()

    assert url == "mysql+pymysql://db.example.test:3306/mindmap?charset=utf8mb4"
    assert "@" not in url


def test_database_url_wins_over_the_db_keys(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("DB_HOST", "db.example.test")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")

    assert default_database_url() == "sqlite://"
    assert default_config()["SQLALCHEMY_DATABASE_URI"] == "sqlite://"


def test_sqlite_default_without_any_database_key(clean_environment):
    assert default_database_url() == DEFAULT_DATABASE_URL
    assert default_config()["SQLALCHEMY_DATABASE_URI"] == DEFAULT_DATABASE_URL


def test_no_credential_value_lives_in_the_code():
    """The configuration module must not carry a credential literal."""
    source = Path(__file__).resolve().parent.parent / "app" / "config.py"
    text = source.read_text(encoding="utf-8")

    # A URL with embedded credentials (scheme://user:password@host).
    credential_literal = re.compile(r"://[^\s\"']*:[^\s\"']*@")
    for line in text.splitlines():
        assert not credential_literal.search(line), line

    # No key is ever assigned a value in the source.
    for key in ("DB_PASSWORD", "DB_USER", "DB_HOST", "DB_NAME"):
        assert f"{key}=" not in text


# --------------------------------------------------------------------------- #
# The automatic seed switch
# --------------------------------------------------------------------------- #
def test_seed_on_start_is_enabled_by_default(monkeypatch):
    monkeypatch.delenv("SEED_ON_START", raising=False)

    assert seed_on_start() is True


@pytest.mark.parametrize("value", ["0", "false", "FALSE", "False", "no", "NO", "No"])
def test_seed_on_start_can_be_switched_off(monkeypatch, value):
    monkeypatch.setenv("SEED_ON_START", value)

    assert seed_on_start() is False


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", "anything"])
def test_seed_on_start_stays_on_for_other_values(monkeypatch, value):
    monkeypatch.setenv("SEED_ON_START", value)

    assert seed_on_start() is True
