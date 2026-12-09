"""docs/METRICS.md and the SQL agree: every metric names a real model column and a real test."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from rollout.config import repo_path

DOC = repo_path("docs/METRICS.md")
TESTS = repo_path("tests/test_models.py")


def metric_rows() -> list[dict]:
    rows = []
    for line in DOC.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[2].startswith("`") and cells[0] != "Metric":
            name, definition, model, column, test = cells
            rows.append(
                {
                    "metric": name,
                    "definition": definition,
                    "model": model.strip("`"),
                    "column": column.strip("`"),
                    "test": test.strip("`"),
                }
            )
    return rows


def test_every_planned_metric_is_documented():
    names = {r["metric"] for r in metric_rows()}
    assert names == {
        "Go-live date",
        "Days to go-live",
        "Live site",
        "Activated",
        "Time to first order",
        "Weekly active site",
        "Order rate vs expected",
        "Retention at week N",
    }


@pytest.mark.parametrize("row", metric_rows(), ids=lambda r: r["metric"])
def test_documented_column_exists_in_its_model(con, row):
    columns = [c[0] for c in con.execute(f"DESCRIBE {row['model']}").fetchall()]
    assert row["column"] in columns


@pytest.mark.parametrize("row", metric_rows(), ids=lambda r: r["metric"])
def test_documented_test_exists(row):
    tree = ast.parse(Path(TESTS).read_text(encoding="utf-8"))
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert row["test"] in names


def test_documented_thresholds_match_the_sql():
    sql = "\n".join(p.read_text(encoding="utf-8") for p in repo_path("src").rglob("*.sql"))
    assert re.search(r"live_users_7d >= 3 AND live_orders_7d >= 1", sql)  # Activated
    assert sql.count("orders, 0) >= 1 AND coalesce(u.users, 0) >= 2") == 2  # weekly, retention
    assert "days_live >= 27" in sql and "expected_weekly_orders * 4.0" in sql  # rate
    assert "ROWS BETWEEN 27 PRECEDING" in sql and "ROWS BETWEEN 6 PRECEDING" in sql
