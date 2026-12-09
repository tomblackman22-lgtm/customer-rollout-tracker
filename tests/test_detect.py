"""The detector's rule machinery on a tiny hand-made features table."""

from __future__ import annotations

import datetime as dt

import duckdb
import pytest

from rollout.tracker.detect import deep_merge, first_flags, flag_sql, run_detector

DAY0 = dt.date(2026, 1, 1)
COLUMNS = {
    "site_id": "VARCHAR",
    "day": "DATE",
    "group_id": "VARCHAR",
    "live_known": "BOOLEAN",
    "days_live": "INT",
    "expected_weekly_orders": "INT",
    "days_since_order": "INT",
    "rate_vs_market": "DOUBLE",
    "rate_vs_expected": "DOUBLE",
    "order_trend_vs_market": "DOUBLE",
    "login_trend": "DOUBLE",
    "champion_login_days_prev28": "INT",
    "champion_login_days_14d": "INT",
    "notice_tickets_28d": "INT",
    "longest_silence_28d": "INT",
}


def features(site_rows: dict[str, list[dict]]):
    """site_id -> one dict per day (day 0, 1, ...). Missing columns take healthy values."""
    healthy = {
        "group_id": "G01",
        "live_known": True,
        "days_live": 200,
        "expected_weekly_orders": 10,
        "days_since_order": 1,
        "rate_vs_market": 1.0,
        "rate_vs_expected": 1.0,
        "order_trend_vs_market": 1.0,
        "login_trend": 1.0,
        "champion_login_days_prev28": 15,
        "champion_login_days_14d": 6,
        "notice_tickets_28d": 0,
        "longest_silence_28d": 0,
    }
    con = duckdb.connect()
    cols = ", ".join(f"{c} {t}" for c, t in COLUMNS.items())
    con.execute(f"CREATE TABLE site_day_features ({cols})")
    for sid, days in site_rows.items():
        for i, row in enumerate(days):
            values = healthy | {"site_id": sid, "day": DAY0 + dt.timedelta(days=i)} | row
            con.execute(
                f"INSERT INTO site_day_features VALUES ({', '.join('?' * len(COLUMNS))})",
                [values[c] for c in COLUMNS],
            )
    return con


LOW = {"login_trend": 0.2}
PARAMS = {"rules": {"login_drop": {"enabled": True, "below": 0.5, "persistence_days": 3}}}


def test_a_rule_must_hold_for_its_persistence_days():
    con = features({"S1": [{}, LOW, LOW, {}, LOW, LOW, LOW, LOW]})
    run_detector(con, PARAMS)
    days = [r[0] for r in con.execute("SELECT day FROM site_day_flags").fetchall()]
    # Days 1-2 are only two in a row; days 4-7 reach three in a row on day 6.
    assert days == [DAY0 + dt.timedelta(days=6), DAY0 + dt.timedelta(days=7)]
    assert first_flags(con)["S1"][1] == [
        "Logins in the last 14 days below 50% of the site's own recent rate"
    ]


def test_notice_ticket_and_silence_switch_rules_off():
    rows = [LOW] * 5
    con = features(
        {
            "plain": rows,
            "notice": [LOW | {"notice_tickets_28d": 1}] * 5,
            "silent": [LOW | {"longest_silence_28d": 9}] * 5,
        }
    )
    params = deep_merge(
        PARAMS,
        {
            "notice_suppresses": ["login_drop"],
            "silence_suppresses": {"days": 7, "rules": ["login_drop"]},
        },
    )
    run_detector(con, params)
    assert set(first_flags(con)) == {"plain"}


def test_settling_period_and_small_sites():
    low_rate = {"rate_vs_market": 0.2, "order_trend_vs_market": 0.2}
    con = features(
        {
            "new": [low_rate | {"days_live": 30}] * 3,
            "small": [low_rate | {"expected_weekly_orders": 4}] * 3,
            "steady": [{"rate_vs_market": 0.2, "order_trend_vs_market": 1.0}] * 3,
            "falling": [low_rate] * 3,
        }
    )
    params = {
        "rules": {
            "low_rate": {
                "enabled": True,
                "below": 0.5,
                "vs_market": True,
                "min_days_live": 56,
                "min_expected_weekly": 5,
                "and_trend_below": 0.6,
            }
        }
    }
    run_detector(con, params)
    assert set(first_flags(con)) == {"falling"}


def test_champion_rule():
    con = features(
        {
            "gone": [{"champion_login_days_14d": 0}],
            "never_active": [{"champion_login_days_prev28": 3, "champion_login_days_14d": 0}],
        }
    )
    run_detector(con, {"rules": {"champion_gone": {"enabled": True, "min_prev_days": 8}}})
    assert set(first_flags(con)) == {"gone"}


def test_no_rules_is_an_error():
    with pytest.raises(ValueError):
        flag_sql({"rules": {"low_rate": {"enabled": False}}})
