"""Builds the tracker's SQL models in DuckDB, as of a given date.

The models are plain `.sql` files in `sql/`, run in file-name order. Each reads the
`as_of` variable, so the same SQL can be built for any day without seeing later records.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb

from rollout.config import load_config

SQL_DIR = Path(__file__).parent / "sql"


def sql_files() -> list[Path]:
    return sorted(SQL_DIR.glob("*.sql"))


def data_end_date() -> dt.date:
    """The last day covered by the data: the default as-of date."""
    window = load_config()["generator"]
    start = window["start_date"]
    if isinstance(start, str):
        start = dt.date.fromisoformat(start)
    return start + dt.timedelta(days=window["days"] - 1)


def build_models(con: duckdb.DuckDBPyConnection, as_of: dt.date | None = None):
    """Run every model against the raw_* tables already in `con`. Returns `con`."""
    as_of = as_of or data_end_date()
    if not isinstance(as_of, dt.date):
        raise TypeError("as_of must be a date")
    con.execute(f"SET VARIABLE as_of = DATE '{as_of.isoformat()}'")
    for path in sql_files():
        con.execute(path.read_text(encoding="utf-8"))
    return con
