"""Loads one seed's raw CSV tables into DuckDB with explicit column types."""

from __future__ import annotations

from pathlib import Path

import duckdb

from rollout.config import load_config, repo_path

TABLES = {
    "groups": {
        "group_id": "VARCHAR",
        "name": "VARCHAR",
        "segment": "VARCHAR",
        "contract_signed": "DATE",
    },
    "owners": {"owner_id": "VARCHAR", "name": "VARCHAR"},
    "sites": {
        "site_id": "VARCHAR",
        "group_id": "VARCHAR",
        "owner_id": "VARCHAR",
        "size_band": "VARCHAR",
        "expected_weekly_orders": "INTEGER",
        "planned_go_live": "DATE",
    },
    "users": {"user_id": "VARCHAR", "site_id": "VARCHAR", "invited_on": "DATE", "role": "VARCHAR"},
    "milestones": {
        "event_id": "VARCHAR",
        "site_id": "VARCHAR",
        "milestone": "VARCHAR",
        "occurred_on": "DATE",
        "recorded_at": "TIMESTAMP",
    },
    "logins": {"user_id": "VARCHAR", "site_id": "VARCHAR", "day": "DATE"},
    "orders": {
        "order_id": "VARCHAR",
        "site_id": "VARCHAR",
        "user_id": "VARCHAR",
        "placed_at": "TIMESTAMP",
        "lines": "INTEGER",
    },
    "tickets": {
        "ticket_id": "VARCHAR",
        "site_id": "VARCHAR",
        "opened_at": "TIMESTAMP",
        "closed_at": "TIMESTAMP",
        "category": "VARCHAR",
        "severity": "VARCHAR",
    },
}


def raw_dir(seed: int) -> Path:
    return repo_path(load_config()["paths_data"]["raw"]) / f"seed_{seed}"


def load_raw(directory: Path, con: duckdb.DuckDBPyConnection | None = None):
    """Create one raw_<table> table per CSV in `directory`. Returns the connection."""
    con = con or duckdb.connect()
    for name, columns in TABLES.items():
        path = (directory / f"{name}.csv").as_posix()
        types = ", ".join(f"'{c}': '{t}'" for c, t in columns.items())
        con.execute(
            f"CREATE OR REPLACE TABLE raw_{name} AS "
            f"SELECT * FROM read_csv('{path}', header = true, columns = {{{types}}})"
        )
    return con
