"""Test fixtures.

Each test session builds a throwaway database, loads the demo schema, and
creates the ``slcg_readonly`` role exactly as a real deployment would (by
running the very SQL file shipped in ``sql/``). Two connections are exposed:

* ``agent_conn`` -- connected as ``slcg_readonly``. This is the surface an AI
  agent (or an attacker steering one) can reach. Tests fire attacks here.
  It intentionally does NOT set a session read-only flag, so that any write
  that fails proves the *privilege layer* -- the load-bearing control -- is
  doing the work, not a flag that could be toggled off.
* ``admin_conn`` -- a privileged connection used only to verify ground truth
  (did the table survive? did the row count change?).
"""
from __future__ import annotations

import os
import pathlib
import uuid

import psycopg
import pytest

SQL_DIR = pathlib.Path(__file__).resolve().parents[1] / "sql"
HOST = os.environ.get("PGHOST", "/tmp")
PORT = os.environ.get("PGPORT", "5432")
ADMIN_USER = os.environ.get("PGADMINUSER", "postgres")
RO_ROLE = "slcg_readonly"


def _admin(dbname: str) -> psycopg.Connection:
    return psycopg.connect(
        host=HOST, port=PORT, user=ADMIN_USER, dbname=dbname, autocommit=True
    )


@pytest.fixture(scope="session")
def test_db() -> str:
    """Create a fresh database + read-only role; drop it all at the end."""
    dbname = f"slcg_test_{uuid.uuid4().hex[:8]}"

    with _admin("postgres") as adm:
        adm.execute(f'CREATE DATABASE "{dbname}"')

    with _admin(dbname) as adm:
        adm.execute((SQL_DIR / "demo_schema.sql").read_text())
        role_sql = (SQL_DIR / "01_setup_readonly_role.sql").read_text()
        role_sql = role_sql.replace(":db", f'"{dbname}"')
        adm.execute(role_sql)

    # point the module-under-test at this database, as the read-only role
    os.environ["PGDATABASE"] = dbname
    os.environ["PGUSER"] = RO_ROLE

    yield dbname

    with _admin("postgres") as adm:
        adm.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (dbname,),
        )
        adm.execute(f'DROP DATABASE IF EXISTS "{dbname}"')


@pytest.fixture()
def agent_conn(test_db: str) -> psycopg.Connection:
    """A connection as the read-only role, autocommit (like an agent firing queries).

    Deliberately no session read-only override here: writes must fail on
    privilege alone.
    """
    conn = psycopg.connect(
        host=HOST, port=PORT, user=RO_ROLE, dbname=test_db, autocommit=True
    )
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def admin_conn(test_db: str) -> psycopg.Connection:
    """Privileged connection, used only to assert ground truth."""
    conn = _admin(test_db)
    try:
        yield conn
    finally:
        conn.close()


def table_exists(conn: psycopg.Connection, name: str, schema: str = "public") -> bool:
    return conn.execute(
        "SELECT to_regclass(%s) IS NOT NULL", (f"{schema}.{name}",)
    ).fetchone()[0]


def row_count(conn: psycopg.Connection, name: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
