"""Every metric against a small hand-worked example.

The example data (RAW) and the `con` fixture are in conftest.py: four invented sites, as
of Sunday 2 March 2025. The expected values below were worked out by hand from the rows
in RAW, following the definitions in docs/METRICS.md. Each site is built to test one or
more rules:

- S0001: the normal path, plus a duplicate go-live record, a duplicate order, a login
  before go-live that must not count towards activation, and an order after the as-of date.
- S0002: live, no orders yet; its own contract milestone differs from its group's date.
- S0003: go-live happened but was recorded after the as-of date, so it is not live yet.
- S0004: go-live never recorded, but it has orders, so go-live is inferred.
"""

from __future__ import annotations

import datetime as dt

import pytest

from rollout.tracker.models import data_end_date, sql_files

D = dt.date.fromisoformat


def site(con, site_id):
    cur = con.execute("SELECT * FROM site_metrics WHERE site_id = ?", [site_id])
    cols = [c[0] for c in cur.description]
    return dict(zip(cols, cur.fetchone(), strict=True))


# --- Go-live date -----------------------------------------------------------------------------


def test_go_live_date_ignores_duplicates_and_unrecorded_milestones(con):
    assert site(con, "S0001")["go_live"] == D("2025-01-20")
    assert site(con, "S0001")["go_live_source"] == "recorded"
    assert site(con, "S0003")["go_live"] is None  # recorded only on 5 March


def test_go_live_is_inferred_from_first_order_when_not_recorded(con):
    s4 = site(con, "S0004")
    assert (s4["go_live"], s4["go_live_source"]) == (D("2025-02-03"), "inferred")


# --- Days to go-live --------------------------------------------------------------------------


def test_days_to_go_live(con):
    assert site(con, "S0001")["days_to_go_live"] == 14  # 6 Jan to 20 Jan
    assert site(con, "S0002")["days_to_go_live"] == 35  # site's own contract, 13 Jan
    assert site(con, "S0003")["days_to_go_live"] is None
    assert site(con, "S0004")["days_to_go_live"] is None  # inferred go-live is not used


# --- Live site --------------------------------------------------------------------------------


def test_live_site(con):
    live = {s: site(con, s)["is_live"] for s in ("S0001", "S0002", "S0003", "S0004")}
    assert live == {"S0001": True, "S0002": True, "S0003": False, "S0004": True}
    on_go_live_day = con.execute(
        "SELECT is_live FROM site_days WHERE site_id = 'S0002' AND day = DATE '2025-02-17'"
    ).fetchone()[0]
    day_before = con.execute(
        "SELECT is_live FROM site_days WHERE site_id = 'S0002' AND day = DATE '2025-02-16'"
    ).fetchone()[0]
    assert (on_go_live_day, day_before) == (True, False)


# --- Activated --------------------------------------------------------------------------------


def test_activation_needs_three_users_after_go_live(con):
    # 22 Jan: only U1 and U2 since go-live (U4's login on 18 Jan is before go-live).
    # 23 Jan: U1, U2, U3 in the 7 days to 23 Jan, and order O1 on 22 Jan.
    assert site(con, "S0001")["activation_date"] == D("2025-01-23")
    assert site(con, "S0002")["activation_date"] is None
    assert site(con, "S0004")["activation_date"] is None  # never 3 users


# --- Time to first order ----------------------------------------------------------------------


def test_time_to_first_order(con):
    s1, s2, s3, s4 = (site(con, s) for s in ("S0001", "S0002", "S0003", "S0004"))
    assert (s1["days_to_first_order"], s1["first_order_status"]) == (2, "ordered")
    assert (s2["days_to_first_order"], s2["first_order_status"]) == (None, "not yet")
    assert (s3["days_to_first_order"], s3["first_order_status"]) == (None, "not live")
    assert (s4["days_to_first_order"], s4["first_order_status"]) == (
        None,
        "go-live not recorded",
    )


# --- Weekly active site -----------------------------------------------------------------------


def test_weekly_active_site(con):
    rows = con.execute(
        "SELECT site_id, week_start, orders, users, weekly_active FROM site_weeks"
    ).fetchall()
    got = {(r[0], r[1].isoformat()): (r[2], r[3], r[4]) for r in rows}
    assert got == {
        ("S0001", "2025-01-20"): (1, 3, True),
        ("S0001", "2025-01-27"): (1, 1, False),
        ("S0001", "2025-02-03"): (1, 2, True),
        ("S0001", "2025-02-10"): (1, 2, True),
        ("S0001", "2025-02-17"): (0, 0, False),
        ("S0001", "2025-02-24"): (0, 0, False),
        ("S0002", "2025-02-17"): (0, 1, False),
        ("S0002", "2025-02-24"): (0, 0, False),
        ("S0004", "2025-02-03"): (1, 2, True),
        ("S0004", "2025-02-10"): (1, 0, False),
        ("S0004", "2025-02-17"): (0, 0, False),
        ("S0004", "2025-02-24"): (0, 0, False),
    }


# --- Order rate vs expected -------------------------------------------------------------------


def test_order_rate_vs_expected(con):
    # S0001: orders 3 Feb to 2 Mar are O3 and O4; expected 10 a week, 40 in 28 days.
    assert site(con, "S0001")["order_rate_vs_expected"] == pytest.approx(2 / 40)
    # S0004: live exactly 28 days (3 Feb to 2 Mar); O5 and O6 against 4 x 4 = 16.
    assert site(con, "S0004")["order_rate_vs_expected"] == pytest.approx(2 / 16)
    # S0002: live only 14 days, so no rate yet.
    assert site(con, "S0002")["order_rate_vs_expected"] is None


# --- Retention at week N ----------------------------------------------------------------------


def test_retention(con):
    per_site = con.execute(
        "SELECT site_id, week_n, retained FROM site_retention ORDER BY ALL"
    ).fetchall()
    # S0001's week 4 is 10-16 Feb (O4, U1 and U3). S0004's is 24 Feb-2 Mar (nothing).
    # S0002's week 4 ends 16 Mar, after the as-of date, so it is not counted.
    assert per_site == [("S0001", 4, True), ("S0004", 4, False)]
    summary = con.execute("SELECT * FROM retention ORDER BY week_n").fetchall()
    assert summary == [(4, 2, 1, 0.5), (8, 0, 0, None), (12, 0, 0, None)]


# --- Staging and the daily table --------------------------------------------------------------


def test_duplicates_and_future_records_are_dropped(con):
    assert con.execute("SELECT count(*) FROM stg_orders").fetchone()[0] == 6
    assert (
        con.execute("SELECT count(*) FROM stg_milestones WHERE site_id = 'S0003'").fetchone()[0]
        == 2
    )


def test_site_days_has_one_row_per_site_per_day(con):
    rows = dict(con.execute("SELECT site_id, count(*) FROM site_days GROUP BY 1").fetchall())
    # From each site's contract date to 2 March: 6 Jan gives 56 days, 13 Jan gives 49.
    assert rows == {"S0001": 56, "S0002": 49, "S0003": 49, "S0004": 56}
    dupes = con.execute(
        "SELECT count(*) FROM (SELECT site_id, day FROM site_days GROUP BY ALL HAVING count(*) > 1)"
    ).fetchone()[0]
    assert dupes == 0
    assert con.execute("SELECT sum(tickets_opened) FROM site_days").fetchone()[0] == 1
    assert con.execute("SELECT sum(orders) FROM site_days").fetchone()[0] == 6


# --- Runner -----------------------------------------------------------------------------------


def test_default_as_of_is_the_last_day_of_the_data():
    assert data_end_date() == D("2026-07-05")


def test_models_run_in_file_name_order():
    names = [p.name for p in sql_files()]
    assert names == sorted(names) and len(names) >= 6
