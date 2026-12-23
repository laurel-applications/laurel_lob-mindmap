from app.config import DEFAULT_DATABASE_URL, default_config, default_database_url


def test_default_config_uses_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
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
