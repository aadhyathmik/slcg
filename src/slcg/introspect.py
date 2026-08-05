"""Read-only schema introspection.

Produces a clean, structured map of a PostgreSQL schema -- tables, columns,
primary keys, foreign keys, and indexes -- from the system catalogs. This is
the *useful* half of SLCG: the context an AI needs to reason about a database,
without ever seeing a row of real data unless explicitly asked to sample it.

Every query here is a plain SELECT against catalog views. Nothing in this file
can mutate anything; the role guarantees that even if a query tried.
"""
from __future__ import annotations

from typing import Any

from .db import readonly_connection


def _rows(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def list_tables(schema: str = "public") -> list[str]:
    """Return the names of base tables in a schema."""
    with readonly_connection() as conn:
        rows = _rows(
            conn,
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = %s AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
            (schema,),
        )
    return [r["table_name"] for r in rows]


def describe_table(table: str, schema: str = "public") -> dict[str, Any]:
    """Return columns, primary key, foreign keys, and indexes for one table."""
    with readonly_connection() as conn:
        columns = _rows(
            conn,
            """
            SELECT column_name,
                   data_type,
                   is_nullable = 'YES' AS nullable,
                   column_default
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema, table),
        )
        if not columns:
            raise ValueError(f"table {schema}.{table!r} not found")

        # NOTE: we query pg_catalog, not information_schema, for keys. The
        # information_schema constraint views are privilege-filtered: a
        # low-privilege read-only role cannot see primary/foreign keys through
        # them (only the table owner can). pg_catalog is world-readable, so it
        # works for exactly the least-privilege role this project insists on.
        pk = _rows(
            conn,
            """
            SELECT a.attname AS column_name
            FROM pg_constraint c
            JOIN pg_class t     ON t.oid = c.conrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord) ON true
            JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
            WHERE c.contype = 'p' AND n.nspname = %s AND t.relname = %s
            ORDER BY k.ord
            """,
            (schema, table),
        )

        fks = _rows(
            conn,
            """
            SELECT a.attname   AS column_name,
                   rt.relname  AS ref_table,
                   ra.attname  AS ref_column
            FROM pg_constraint c
            JOIN pg_class t     ON t.oid = c.conrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN unnest(c.conkey)  WITH ORDINALITY AS k(attnum, ord)  ON true
            JOIN unnest(c.confkey) WITH ORDINALITY AS fk(attnum, ord) ON fk.ord = k.ord
            JOIN pg_attribute a   ON a.attrelid = c.conrelid  AND a.attnum = k.attnum
            JOIN pg_class rt      ON rt.oid = c.confrelid
            JOIN pg_attribute ra  ON ra.attrelid = c.confrelid AND ra.attnum = fk.attnum
            WHERE c.contype = 'f' AND n.nspname = %s AND t.relname = %s
            ORDER BY k.ord
            """,
            (schema, table),
        )

        # Index details come from pg_catalog (information_schema doesn't expose them well).
        indexes = _rows(
            conn,
            """
            SELECT i.relname AS index_name,
                   ix.indisunique AS is_unique,
                   a.attname AS column_name
            FROM pg_class t
            JOIN pg_index ix     ON t.oid = ix.indrelid
            JOIN pg_class i      ON i.oid = ix.indexrelid
            JOIN pg_attribute a  ON a.attrelid = t.oid AND a.attnum = ANY(ix.indkey)
            JOIN pg_namespace n  ON n.oid = t.relnamespace
            WHERE n.nspname = %s AND t.relname = %s
            ORDER BY i.relname, a.attnum
            """,
            (schema, table),
        )

    # fold index rows into one entry per index
    idx_map: dict[str, dict[str, Any]] = {}
    for row in indexes:
        entry = idx_map.setdefault(
            row["index_name"],
            {"name": row["index_name"], "unique": row["is_unique"], "columns": []},
        )
        entry["columns"].append(row["column_name"])

    return {
        "schema": schema,
        "table": table,
        "columns": columns,
        "primary_key": [r["column_name"] for r in pk],
        "foreign_keys": [
            {
                "column": r["column_name"],
                "references_table": r["ref_table"],
                "references_column": r["ref_column"],
            }
            for r in fks
        ],
        "indexes": list(idx_map.values()),
    }


def schema_map(schema: str = "public") -> dict[str, Any]:
    """Return the full structured schema map for a schema."""
    with readonly_connection() as conn:
        dbname = _rows(conn, "SELECT current_database() AS db")[0]["db"]
    tables = [describe_table(t, schema) for t in list_tables(schema)]
    return {"database": dbname, "schema": schema, "tables": tables}
