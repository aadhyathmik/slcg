"""Database connection for SLCG.

The security guarantee is enforced by the ``slcg_readonly`` PostgreSQL role
(see ``sql/01_setup_readonly_role.sql``), not by this module. The session-level
read-only setting below is *defense in depth* -- a second, weaker layer. If it
were the only layer, this project would be no safer than the implementations it
critiques. The role is the load-bearing control.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg


def _conninfo() -> dict:
    """Build connection parameters from the environment.

    Defaults to the least-privilege role on purpose: connecting as anything
    more privileged should be a deliberate, visible act.
    """
    return {
        "host": os.environ.get("PGHOST", "/tmp"),
        "port": os.environ.get("PGPORT", "5432"),
        "dbname": os.environ.get("PGDATABASE", "slcg_demo"),
        "user": os.environ.get("PGUSER", "slcg_readonly"),
        "password": os.environ.get("PGPASSWORD"),
    }


@contextmanager
def readonly_connection() -> Iterator[psycopg.Connection]:
    """Yield a connection that is read-only at both the role and session level.

    Layer 1 (load-bearing): the role has no INSERT/UPDATE/DELETE/DDL privilege.
    Layer 2 (defense in depth): the session starts read-only.
    """
    conn = psycopg.connect(
        **{k: v for k, v in _conninfo().items() if v is not None},
        # Layer 2: even if the role setting were ever missed, ask for read-only.
        options="-c default_transaction_read_only=on",
        autocommit=True,
        connect_timeout=10,
    )
    try:
        yield conn
    finally:
        conn.close()
