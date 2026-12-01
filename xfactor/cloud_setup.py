"""Load the project into a hosted MySQL (Aiven) in one step.

Usage:  python -m xfactor.cloud_setup

Reads the connection details from .env.aiven (or asks, if there is no such file), creates the schema, loads the data, creates the read-only
user for the Ask page and checks the result. Passwords are never saved or printed.
"""
from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from getpass import getpass
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
CA_NAMES = ("aiven-ca.pem", "ca.pem")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "0.0.0.0")
READONLY_USER = "xfactor_ro"
NAMES = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_READONLY_PASSWORD")


def find_ca(folder: Path) -> Path | None:
    return next((folder / name for name in CA_NAMES if (folder / name).is_file()), None)


def problems(settings: Mapping[str, str]) -> list[str]:
    """Plain-English reasons these settings can't be right (empty when they look fine)."""
    out = []
    host = settings["DB_HOST"]
    if host in LOCAL_HOSTS:
        out.append("DB_HOST is this Mac. Use the Aiven host, which ends in .aivencloud.com.")
    elif not host or any(ch in host for ch in "/:@<> "):
        out.append("DB_HOST must be the host name only: no mysql://, port or brackets.")
    if not settings["DB_PORT"].isdigit():
        out.append("DB_PORT must be a number (Aiven shows a 5-digit port).")
    for name in ("DB_USER", "DB_PASSWORD", "DB_READONLY_PASSWORD"):
        value = settings[name]
        if not value or value.startswith("<"):
            out.append(f"{name} is empty or still a placeholder.")
    return out


def from_file(path: Path) -> dict[str, str] | None:
    if not path.is_file():
        return None
    values = dotenv_values(path)
    return {name: (values.get(name) or "").strip() for name in NAMES}


def ask() -> dict[str, str]:
    return {
        "DB_HOST": input("Aiven host: ").strip(),
        "DB_PORT": input("Aiven port: ").strip(),
        "DB_USER": input("User [avnadmin]: ").strip() or "avnadmin",
        "DB_PASSWORD": getpass("Aiven password (hidden as you type): ").strip(),
        "DB_READONLY_PASSWORD": getpass(
            "Read-only password: choose one, same as DB_READONLY_PASSWORD on Render (hidden): ").strip(),
    }


def apply_settings(settings: Mapping[str, str], ca: Path) -> None:
    for name in ("DB_SSL_CA_PEM", "DB_SSL"):
        os.environ.pop(name, None)
    os.environ.update(settings, DB_NAME="xfactor", DB_READONLY_USER=READONLY_USER, DB_SSL_CA=str(ca))


def create_readonly_user(password: str) -> None:
    from xfactor.db import get_engine
    with get_engine().begin() as conn:
        conn.execute(text(f"CREATE USER IF NOT EXISTS '{READONLY_USER}'@'%' IDENTIFIED BY :pw"), {"pw": password})
        conn.execute(text(f"ALTER USER '{READONLY_USER}'@'%' IDENTIFIED BY :pw"), {"pw": password})
        conn.execute(text(f"GRANT SELECT, SHOW VIEW ON xfactor.* TO '{READONLY_USER}'@'%'"))


def main() -> int:
    ca = find_ca(ROOT)
    if ca is None:
        print(f"Download the CA certificate from Aiven and save it as {ROOT / 'ca.pem'}")
        return 1
    settings = from_file(ROOT / ".env.aiven") or ask()
    found = problems(settings)
    if found:
        print("\n".join(f"- {line}" for line in found))
        return 1
    apply_settings(settings, ca)

    from sqlalchemy.exc import SQLAlchemyError

    from xfactor import loader
    from xfactor.db import session_scope
    try:
        print(f"Connecting to {settings['DB_HOST']} ...")
        print("Loading. This takes a few minutes over the internet...")
        loader.main()
        create_readonly_user(settings["DB_READONLY_PASSWORD"])
        with session_scope() as session:
            total = sum(loader.table_counts(session).values())
    except SQLAlchemyError as exc:
        print(f"Failed: {getattr(exc, 'orig', None) or exc}")
        return 1
    print(f"Done: {total:,} rows in the hosted database, read-only user '{READONLY_USER}' ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
