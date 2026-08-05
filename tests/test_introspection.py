"""Introspection tests -- prove the useful half works, as the read-only role."""
from __future__ import annotations

from slcg import introspect


def test_list_tables(test_db):
    assert introspect.list_tables() == ["customers", "orders"]


def test_describe_table_columns(test_db):
    d = introspect.describe_table("customers")
    names = [c["column_name"] for c in d["columns"]]
    assert names == ["id", "email", "full_name", "created_at"]


def test_primary_key_detected(test_db):
    # PKs are read from pg_catalog, so a low-privilege role can still see them.
    assert introspect.describe_table("orders")["primary_key"] == ["id"]


def test_foreign_key_detected(test_db):
    fks = introspect.describe_table("orders")["foreign_keys"]
    assert fks == [
        {"column": "customer_id", "references_table": "customers", "references_column": "id"}
    ]


def test_indexes_detected(test_db):
    idx_names = {i["name"] for i in introspect.describe_table("orders")["indexes"]}
    assert {"idx_orders_customer", "idx_orders_status"} <= idx_names


def test_schema_map_structure(test_db):
    m = introspect.schema_map()
    assert m["schema"] == "public"
    assert {t["table"] for t in m["tables"]} == {"customers", "orders"}
