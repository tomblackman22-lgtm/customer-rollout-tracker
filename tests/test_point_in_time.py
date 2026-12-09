"""The detector's inputs use only what was known on each day.

The full build (as of the last day) computes features for every day. Rebuilding as of a
sample day, with every later record cut away, must give the same features for that day.
If any feature looked ahead (a later milestone record, a later order, a ticket closed
later), the two would differ.
"""

from __future__ import annotations

import datetime as dt

import pytest

from rollout.generator import generate
from rollout.tracker.load import load_raw
from rollout.tracker.models import build_models

SEED = 7
DAYS = [dt.date(2025, 6, 2), dt.date(2025, 12, 24), dt.date(2026, 4, 15)]


@pytest.fixture(scope="module")
def raw(tmp_path_factory):
    root = tmp_path_factory.mktemp("pit")
    generate(SEED, root / "raw", root / "truth")
    return root / "raw" / f"seed_{SEED}"


@pytest.fixture(scope="module")
def full(raw):
    return build_models(load_raw(raw))


def rows(con, day):
    cur = con.execute("SELECT * FROM site_day_features WHERE day = ? ORDER BY site_id", [day])
    cols = [c[0] for c in cur.description]
    return {r[0]: dict(zip(cols, r, strict=True)) for r in cur.fetchall()}


@pytest.mark.parametrize("day", DAYS, ids=str)
def test_features_match_a_rebuild_as_of_that_day(raw, full, day):
    then = rows(build_models(load_raw(raw), day), day)
    now = rows(full, day)
    shared = sorted(set(then) & set(now))
    assert len(shared) > 50
    differences = [
        (site, key, then[site][key], now[site][key])
        for site in shared
        for key in now[site]
        if then[site][key] != now[site][key]
        and not (
            isinstance(now[site][key], float) and now[site][key] == pytest.approx(then[site][key])
        )
    ]
    assert differences == []
