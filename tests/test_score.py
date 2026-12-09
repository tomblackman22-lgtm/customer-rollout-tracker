"""Scoring against ground truth, on hand-built cases at the edges of the useful window.

A stalling site is caught if its first flag is between 60 days before and 28 days after
its stall date. Undecided sites are left out. The counting unit is the site.
"""

from __future__ import annotations

import datetime as dt

from rollout.evaluation.score import across, score_seed

STALL = dt.date(2026, 3, 1)


def site(sid, stalls, scenario="x"):
    return {
        "site_id": sid,
        "stalls": stalls,
        "stall_date": STALL.isoformat() if stalls else None,
        "scenario": scenario,
    }


def flag(days_before_stall):
    return (STALL - dt.timedelta(days=days_before_stall), ["reason"])


TRUTH = {
    "sites": [
        site("A", True),  # flagged 60 days early: caught (edge)
        site("B", True),  # flagged 61 days early: too early, missed
        site("C", True),  # flagged 28 days late: caught (edge)
        site("D", True),  # flagged 29 days late: too late, missed
        site("E", True),  # never flagged: missed
        site("F", False, "healthy"),  # flagged: false alarm
        site("G", False, "healthy"),  # not flagged
        site("H", None),  # undecided: ignored even though flagged
    ]
}
FIRST = {"A": flag(60), "B": flag(61), "C": flag(-28), "D": flag(-29), "F": flag(0), "H": flag(0)}


def test_window_edges_and_counts():
    r = score_seed(TRUTH, FIRST)
    assert r["stalling_sites"] == 5
    assert r["caught"] == 2  # A and C
    assert r["flagged_sites"] == 5  # A, B, C, D, F (H is undecided)
    assert r["recall"] == 0.4
    assert r["precision"] == 0.4  # A and C of the five flagged
    assert r["warning_days"] == [-28, 60]
    assert r["median_warning_days"] == 16
    assert {m["site_id"] for m in r["missed"]} == {"B", "D", "E"}
    assert [m["site_id"] for m in r["false_alarms"]] == ["F"]
    assert r["flagged_too_early"] == 1


def test_no_flags_at_all():
    r = score_seed(TRUTH, {})
    assert (r["recall"], r["precision"], r["median_warning_days"]) == (0.0, None, None)


def test_across_seeds_gives_mean_and_range():
    one = score_seed(TRUTH, FIRST)
    two = score_seed(TRUTH, {"A": flag(10), "C": flag(0), "E": flag(5)})
    a = across([one, two])
    assert a["recall"] == {"mean": 0.5, "min": 0.4, "max": 0.6}
    assert a["precision"] == {"mean": 0.7, "min": 0.4, "max": 1.0}
    assert a["missed_by_scenario"] == {"x": 5}
