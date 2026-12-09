"""Every figure in a weekly review, computed from the models as they stood on the Sunday.

For the week Monday `week_start` to Sunday `week_end`, the models are rebuilt with
`as_of = week_end`, so nothing recorded after that Sunday is seen. The frozen detector and
the action list then run on the same connection, so the flags are the ones an owner would
have seen that day.

`weekly_figures` returns a dict with three parts:

- `figures`: named single values (counts, percentages, changes, dates);
- `owners`: one row per owner;
- `flagged`: one row per site flagged on the Sunday, in action-list order;
- `trend`: weekly active and live sites for the last 12 weeks, for the chart.

Percentages are whole numbers and changes are worked out here, so the summary never needs
to do arithmetic. Every number the review shows comes from this dict.
"""

from __future__ import annotations

import datetime as dt

import duckdb

from rollout.actions import build_actions
from rollout.tracker.detect import run_detector
from rollout.tracker.load import load_raw, raw_dir
from rollout.tracker.models import build_models

TREND_WEEKS = 12


def week_con(seed: int, week_end: dt.date, params: dict) -> duckdb.DuckDBPyConnection:
    """Models, flags and action lists for one seed, as known on `week_end`."""
    con = load_raw(raw_dir(seed))
    build_models(con, week_end)
    run_detector(con, params)
    build_actions(con, params)
    return con


def _one(con, sql: str, params: list | None = None):
    return con.execute(sql, params or []).fetchone()[0]


def _pct(part, whole) -> int | None:
    if not whole:
        return None
    return round(100 * part / whole)


def _change_pct(now, before) -> int | None:
    if not before:
        return None
    return round(100 * (now - before) / before)


def weekly_figures(con: duckdb.DuckDBPyConnection, week_start: dt.date) -> dict:
    """All review figures for the week starting `week_start` (a Monday)."""
    if week_start.weekday() != 0:
        raise ValueError(f"{week_start} is not a Monday")
    end = week_start + dt.timedelta(days=6)
    prev = week_start - dt.timedelta(days=7)
    prev_end = end - dt.timedelta(days=7)

    contracted = _one(con, "SELECT count(*) FROM site_status WHERE contract_signed <= ?", [end])
    live = _one(con, "SELECT count(*) FROM site_metrics WHERE is_live")
    went_live = _one(
        con, "SELECT count(*) FROM site_status WHERE go_live BETWEEN ? AND ?", [week_start, end]
    )
    onboarding = _one(
        con,
        "SELECT count(*) FROM site_status WHERE contract_signed <= ? "
        "AND (go_live IS NULL OR go_live > ?)",
        [end, end],
    )
    past_plan = _one(
        con,
        "SELECT count(*) FROM site_status WHERE contract_signed <= ? "
        "AND (go_live IS NULL OR go_live > ?) AND planned_go_live < ?",
        [end, end, end],
    )

    def week_totals(start):
        return con.execute(
            "SELECT count(*), coalesce(sum(CAST(w.weekly_active AS INT)), 0), "
            "coalesce(sum(w.orders), 0), coalesce(sum(s.expected_weekly_orders), 0) "
            "FROM site_weeks AS w JOIN stg_sites AS s USING (site_id) WHERE w.week_start = ?",
            [start],
        ).fetchone()

    in_week, active, orders, expected = week_totals(week_start)
    _, active_prev, orders_prev, _ = week_totals(prev)

    flagged_now = {
        r[0]
        for r in con.execute(
            "SELECT DISTINCT site_id FROM owner_actions WHERE day = ?", [end]
        ).fetchall()
    }
    flagged_before = {
        r[0]
        for r in con.execute(
            "SELECT DISTINCT site_id FROM owner_actions WHERE day = ?", [prev_end]
        ).fetchall()
    }
    # Flagged on the Sunday, with the flag starting this week: the owner table adds up to it.
    new_flags = _one(
        con,
        "SELECT count(DISTINCT site_id) FROM owner_actions WHERE day = ? AND flagged_since >= ?",
        [end, week_start],
    )

    retention = {
        n: (eligible, retained)
        for n, eligible, retained in con.execute(
            "SELECT week_n, sites_eligible, sites_retained FROM retention"
        ).fetchall()
    }
    median_first_order = _one(con, "SELECT median(days_to_first_order) FROM site_metrics")

    figures = {
        "week_start": week_start.isoformat(),
        "week_end": end.isoformat(),
        "sites_contracted": contracted,
        "sites_live": live,
        "sites_went_live_this_week": went_live,
        "sites_onboarding": onboarding,
        "sites_onboarding_past_planned_go_live": past_plan,
        "sites_live_in_week": in_week,
        "weekly_active_sites": active,
        "weekly_active_pct": _pct(active, in_week),
        "weekly_active_sites_last_week": active_prev,
        "weekly_active_change": active - active_prev,
        "orders_this_week": orders,
        "orders_last_week": orders_prev,
        "orders_change": orders - orders_prev,
        "orders_change_pct": _change_pct(orders, orders_prev),
        "orders_vs_expected_pct": _pct(orders, expected),
        "sites_flagged": len(flagged_now),
        "sites_flagged_last_week": len(flagged_before),
        "sites_newly_flagged_this_week": new_flags,
        "sites_no_longer_flagged": len(flagged_before - flagged_now),
        "median_days_to_first_order": (
            None if median_first_order is None else round(float(median_first_order))
        ),
    }
    for n in (4, 8, 12):
        eligible, retained = retention.get(n, (0, 0))
        figures[f"retention_week_{n}_pct"] = _pct(retained, eligible)
        figures[f"retention_week_{n}_sites"] = eligible

    owners = [
        dict(
            zip(
                ("owner", "sites_live", "weekly_active", "flagged", "newly_flagged"), r, strict=True
            )
        )
        for r in con.execute(
            """
SELECT o.name,
    count(DISTINCT m.site_id) FILTER (WHERE m.is_live),
    count(DISTINCT w.site_id) FILTER (WHERE w.weekly_active),
    count(DISTINCT a.site_id),
    count(DISTINCT a.site_id) FILTER (WHERE a.flagged_since BETWEEN ? AND ?)
FROM raw_owners AS o
LEFT JOIN site_metrics AS m ON m.owner_id = o.owner_id
LEFT JOIN site_weeks AS w ON w.site_id = m.site_id AND w.week_start = ?
LEFT JOIN owner_actions AS a ON a.owner_id = o.owner_id AND a.day = ?
GROUP BY o.owner_id, o.name
ORDER BY o.owner_id
""",
            [week_start, end, week_start, end],
        ).fetchall()
    ]

    flagged = [
        {
            "site": site,
            "owner": owner,
            "flagged_since": since.isoformat(),
            "new_this_week": since >= week_start,
            "reason": reason,
            "expected_weekly_orders": expected_orders,
        }
        for site, owner, since, reason, expected_orders in con.execute(
            """
SELECT a.site_id, a.owner_name, a.flagged_since, a.reasons[1], a.expected_weekly_orders
FROM owner_actions AS a
WHERE a.day = ?
ORDER BY a.flagged_since >= ? DESC, a.expected_weekly_orders DESC, a.site_id
""",
            [end, week_start],
        ).fetchall()
    ]

    first_trend = week_start - dt.timedelta(days=7 * (TREND_WEEKS - 1))
    trend = [
        {"week_start": w.isoformat(), "sites_live": n, "weekly_active": a}
        for w, n, a in con.execute(
            "SELECT week_start, count(*), sum(CAST(weekly_active AS INT)) FROM site_weeks "
            "WHERE week_start BETWEEN ? AND ? GROUP BY 1 ORDER BY 1",
            [first_trend, week_start],
        ).fetchall()
    ]
    return {
        "figures": figures,
        "owners": owners,
        "flagged": flagged,
        "trend_weeks": TREND_WEEKS,
        "trend": trend,
    }
