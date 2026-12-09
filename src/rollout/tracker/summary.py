"""Headline figures from the built models, for one seed and across seeds."""

from __future__ import annotations

import statistics


def one(con, sql: str):
    return con.execute(sql).fetchone()[0]


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def summarise_models(con) -> dict:
    """Headline metrics from a connection where build_models has run."""
    live = one(con, "SELECT count(*) FROM site_metrics WHERE is_live")
    retention = {
        f"week_{n}": _r(share)
        for n, share in con.execute("SELECT week_n, retention_share FROM retention").fetchall()
    }
    last_week = one(con, "SELECT max(week_start) FROM site_weeks")
    rate_by_band = dict(
        con.execute(
            "SELECT size_band, round(median(order_rate_vs_expected), 3) FROM site_metrics "
            "WHERE order_rate_vs_expected IS NOT NULL GROUP BY 1 ORDER BY 1"
        ).fetchall()
    )
    return {
        "sites": one(con, "SELECT count(*) FROM site_metrics"),
        "live_sites": live,
        "not_live_sites": one(con, "SELECT count(*) FROM site_metrics WHERE NOT is_live"),
        "go_live_inferred": one(
            con, "SELECT count(*) FROM site_metrics WHERE go_live_source = 'inferred'"
        ),
        "median_days_to_go_live": _r(
            one(con, "SELECT median(days_to_go_live) FROM site_metrics"), 1
        ),
        "median_days_to_first_order": _r(
            one(con, "SELECT median(days_to_first_order) FROM site_metrics"), 1
        ),
        "live_not_yet_ordered": one(
            con, "SELECT count(*) FROM site_metrics WHERE first_order_status = 'not yet'"
        ),
        "activated_share_of_live": _r(
            one(con, "SELECT count(*) FROM site_metrics WHERE activation_date IS NOT NULL") / live
        ),
        "median_days_go_live_to_activation": _r(
            one(con, "SELECT median(activation_date - go_live) FROM site_metrics"), 1
        ),
        "weekly_active_share_last_week": _r(
            one(
                con,
                "SELECT avg(CAST(weekly_active AS INT)) FROM site_weeks "
                f"WHERE week_start = DATE '{last_week}'",
            )
        ),
        "retention": retention,
        "median_order_rate_vs_expected_by_band": {k: float(v) for k, v in rate_by_band.items()},
        "sites_below_quarter_of_expected": one(
            con, "SELECT count(*) FROM site_metrics WHERE order_rate_vs_expected < 0.25"
        ),
        "duplicate_orders_removed": one(
            con, "SELECT (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM stg_orders)"
        ),
        "duplicate_milestones_removed": one(con, "SELECT sum(records - 1) FROM stg_milestones"),
        "site_days": one(con, "SELECT count(*) FROM site_days"),
    }


def _spread(values: list) -> dict:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"mean": None, "min": None, "max": None}
    return {"mean": round(statistics.fmean(vals), 3), "min": min(vals), "max": max(vals)}


def summarise_across(per_seed: list[dict]) -> dict:
    """Mean, min and max of every number in the per-seed summaries (nested keys flattened)."""

    def flat(d: dict, prefix: str = "") -> dict:
        out = {}
        for k, v in d.items():
            if isinstance(v, dict):
                out |= flat(v, f"{prefix}{k}.")
            elif k != "seed":
                out[f"{prefix}{k}"] = v
        return out

    flats = [flat(s) for s in per_seed]
    across: dict = {}
    for key in flats[0]:
        node = across
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = _spread([f.get(key) for f in flats])
    return across
