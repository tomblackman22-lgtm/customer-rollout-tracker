"""The daily action list, on hand-worked cases.

One owner (Asha, O1) on 10 March 2025, with flags written by hand. Expected list:

1. S0003: new this week (flags began 7 March), 8 orders a week. Two rules fire; the more
   specific one (lead user gone) gives the reason and the next step.
2. S0002: new today, 4 orders a week.
3. S0005: flagged 8 to 18 February, then again from 8 March: a new run, so new this week,
   3 orders a week.
4. S0001: flagged since 18 February, 10 orders a week. Bigger, but an old flag.
5. S0004: flagged since 18 February, 10 orders a week; ties with S0001, so by site code.

S0006 belongs to Ben (O2) and must not appear in Asha's list.
"""

from __future__ import annotations

import datetime as dt

import duckdb
import pytest

from rollout.evaluation.actions import _right
from rollout.evaluation.devruns import frozen_params
from rollout.tracker.actions import NEXT_STEPS, RULE_ORDER, action_list, build_actions, describe
from rollout.tracker.detect import RULES, enabled_rules

DAY = dt.date(2025, 3, 10)


def _span(start: str, end: str):
    d, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    while d <= last:
        yield d
        d += dt.timedelta(days=1)


@pytest.fixture()
def con():
    params = frozen_params()
    reason = {name: r for name, (_, r) in enabled_rules(params).items()}
    c = duckdb.connect()
    c.execute(
        "CREATE TABLE stg_sites (site_id VARCHAR, group_id VARCHAR, owner_id VARCHAR, "
        "expected_weekly_orders INT)"
    )
    c.executemany(
        "INSERT INTO stg_sites VALUES (?, 'G1', ?, ?)",
        [
            ("S0001", "O1", 10),
            ("S0002", "O1", 4),
            ("S0003", "O1", 8),
            ("S0004", "O1", 10),
            ("S0005", "O1", 3),
            ("S0006", "O2", 50),
        ],
    )
    c.execute("CREATE TABLE raw_owners (owner_id VARCHAR, name VARCHAR)")
    c.executemany("INSERT INTO raw_owners VALUES (?, ?)", [("O1", "Asha"), ("O2", "Ben")])
    c.execute(
        "CREATE TABLE site_day_flags (site_id VARCHAR, day DATE, group_id VARCHAR, "
        "reasons VARCHAR[])"
    )
    rows = []
    for d in _span("2025-02-18", "2025-03-10"):
        rows.append(("S0001", d, [reason["low_rate"]]))
        rows.append(("S0004", d, [reason["low_rate"]]))
        rows.append(("S0006", d, [reason["low_rate"]]))
    rows.append(("S0002", DAY, [reason["ticket_burst"]]))
    for d in _span("2025-03-07", "2025-03-10"):
        rows.append(("S0003", d, [reason["low_rate"], reason["champion_gone"]]))
    for d in [*_span("2025-02-08", "2025-02-18"), *_span("2025-03-08", "2025-03-10")]:
        rows.append(("S0005", d, [reason["login_drop"]]))
    c.executemany("INSERT INTO site_day_flags VALUES (?, ?, 'G1', ?)", rows)
    build_actions(c, params)
    yield c
    c.close()


def test_order_matches_the_hand_worked_list(con):
    items = action_list(con, "O1", DAY)
    assert [i["site_id"] for i in items] == ["S0003", "S0002", "S0005", "S0001", "S0004"]
    assert [i["rank"] for i in items] == [1, 2, 3, 4, 5]


def test_new_today_new_this_week_and_old_flags(con):
    by = {i["site_id"]: i for i in action_list(con, "O1", DAY)}
    assert by["S0002"]["new_flag"] and by["S0002"]["new_this_week"]
    assert not by["S0003"]["new_flag"] and by["S0003"]["new_this_week"]
    assert by["S0003"]["flagged_since"] == dt.date(2025, 3, 7)
    assert by["S0005"]["flagged_since"] == dt.date(2025, 3, 8)  # the gap starts a new run
    assert not by["S0001"]["new_this_week"]
    assert by["S0001"]["flagged_since"] == dt.date(2025, 2, 18)


def test_most_specific_rule_gives_reason_and_next_step(con):
    s3 = action_list(con, "O1", DAY)[0]
    assert s3["lead_rule"] == "champion_gone"
    assert s3["reasons"][0] == RULES["champion_gone"][1]
    assert s3["next_step"] == NEXT_STEPS["champion_gone"]
    assert len(s3["reasons"]) == 2


def test_other_owners_sites_stay_off_the_list(con):
    assert "S0006" not in {i["site_id"] for i in action_list(con, "O1", DAY)}
    assert [i["site_id"] for i in action_list(con, "O2", DAY)] == ["S0006"]


def test_describe_is_one_plain_line(con):
    line = describe(action_list(con, "O1", DAY)[1])
    assert line == (
        "2. S0002 (new today): 3+ high-severity tickets in 14 days. "
        "4 orders a week expected. " + NEXT_STEPS["ticket_burst"]
    )
    assert "\n" not in line


def test_every_rule_has_a_place_and_a_next_step():
    assert set(RULE_ORDER) == set(RULES) == set(NEXT_STEPS)


def test_a_flag_counts_as_right_once_the_site_has_stalled_or_soon_will():
    sites = {
        "A": {"stalls": True, "stall_date": "2025-01-01"},
        "B": {"stalls": True, "stall_date": "2025-05-31"},
        "C": {"stalls": False, "stall_date": None},
        "D": {"stalls": None, "stall_date": None},
    }
    day = dt.date(2025, 4, 1)
    assert _right(sites, "A", day) is True  # stalled months ago: still needs action
    assert _right(sites, "B", day) is True  # stalls 60 days later
    assert _right(sites, "B", dt.date(2025, 3, 1)) is False  # more than 60 days ahead
    assert _right(sites, "C", day) is False
    assert _right(sites, "D", day) is None
