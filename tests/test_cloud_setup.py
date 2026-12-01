"""The one-command cloud load, and what the site says when its database settings are wrong."""
import pytest

from xfactor import cloud_setup
from xfactor.db import DatabaseConfigError, connect_args
from xfactor.web import create_app

GOOD = {"DB_HOST": "db.example.aivencloud.com", "DB_PORT": "12345", "DB_USER": "avnadmin",
        "DB_PASSWORD": "placeholder", "DB_READONLY_PASSWORD": "placeholder-ro"}


@pytest.fixture()
def no_ssl_env(monkeypatch):
    for name in ("DB_SSL_CA", "DB_SSL_CA_PEM", "DB_SSL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_good_settings_have_no_problems():
    assert cloud_setup.problems(GOOD) == []


@pytest.mark.parametrize("name, value, word", [
    ("DB_HOST", "127.0.0.1", "this Mac"),
    ("DB_HOST", "localhost", "this Mac"),
    ("DB_HOST", "mysql://avnadmin@db.example.com:1/defaultdb", "host name only"),
    ("DB_HOST", "db.example.com:12345", "host name only"),
    ("DB_PORT", "abc", "DB_PORT"),
    ("DB_PASSWORD", "", "DB_PASSWORD"),
    ("DB_PASSWORD", "<aiven password>", "DB_PASSWORD"),
    ("DB_READONLY_PASSWORD", "<ropassword>", "DB_READONLY_PASSWORD"),
])
def test_bad_settings_are_named(name, value, word):
    found = cloud_setup.problems({**GOOD, name: value})
    assert len(found) == 1 and word in found[0]


def test_find_ca_accepts_either_file_name(tmp_path):
    assert cloud_setup.find_ca(tmp_path) is None
    (tmp_path / "ca.pem").write_text("x")
    assert cloud_setup.find_ca(tmp_path).name == "ca.pem"
    (tmp_path / "aiven-ca.pem").write_text("x")
    assert cloud_setup.find_ca(tmp_path).name == "aiven-ca.pem"


def test_missing_ca_file_is_explained(no_ssl_env):
    no_ssl_env.setenv("DB_SSL_CA", "/etc/secrets/does-not-exist")
    with pytest.raises(DatabaseConfigError, match="/etc/secrets/does-not-exist"):
        connect_args()


def test_pasted_ca_wins_over_a_missing_file(no_ssl_env):
    no_ssl_env.setenv("DB_SSL_CA", "/etc/secrets/does-not-exist")
    no_ssl_env.setenv("DB_SSL_CA_PEM", "not a certificate")
    with pytest.raises(DatabaseConfigError, match="DB_SSL_CA_PEM"):
        connect_args()


@pytest.mark.parametrize("path, is_json", [("/", False), ("/api/", True)])
def test_unreachable_database_gives_503_not_a_bare_500(monkeypatch, path, is_json):
    def broken():
        raise DatabaseConfigError("certificate file not found")
    monkeypatch.setattr("xfactor.db.get_engine", broken)
    response = create_app().test_client().get(path)
    assert response.status_code == 503 and response.is_json is is_json
    assert "database" in response.get_data(as_text=True).lower()
    assert "certificate file" not in response.get_data(as_text=True)  # details stay in the log


def test_api_ignores_a_bad_page_number(loaded_db):
    assert create_app().test_client().get("/api/tables/hometown?page=abc").get_json()["page"] == 1


def test_settings_come_from_the_cloud_env_file(tmp_path):
    path = tmp_path / ".env.aiven"
    assert cloud_setup.from_file(path) is None
    path.write_text("\n".join(f"{k}={v}" for k, v in GOOD.items()) + "\nFLASK_SECRET_KEY=x\n")
    assert cloud_setup.from_file(path) == GOOD


def test_a_copied_local_env_file_is_refused(tmp_path):
    path = tmp_path / ".env.aiven"
    path.write_text("DB_HOST=127.0.0.1\nDB_PORT=3306\nDB_USER=u\nDB_PASSWORD=p\nDB_READONLY_PASSWORD=r\n")
    assert "this Mac" in cloud_setup.problems(cloud_setup.from_file(path))[0]
