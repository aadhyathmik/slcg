"""SLCG MCP server.

Exposes read-only schema introspection to any MCP client (Claude Desktop,
Cursor, etc.). Every tool here can only read, because the underlying connection
uses the ``slcg_readonly`` role. There is deliberately no ``run_sql`` tool:
handing an agent an arbitrary-SQL execution tool and hoping to filter its input
is the anti-pattern this project exists to reject.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import introspect

mcp = FastMCP("slcg")


@mcp.tool()
def list_tables(schema: str = "public") -> list[str]:
    """List base tables in the given schema."""
    return introspect.list_tables(schema)


@mcp.tool()
def describe_table(table: str, schema: str = "public") -> dict:
    """Describe one table: columns, primary key, foreign keys, and indexes."""
    return introspect.describe_table(table, schema)


@mcp.tool()
def schema_map(schema: str = "public") -> dict:
    """Return the full structured schema map for the given schema."""
    return introspect.schema_map(schema)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
