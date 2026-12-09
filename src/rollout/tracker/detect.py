"""The at-risk detector: rules over the point-in-time features, set by a parameter dict.

Each rule is a condition on `site_day_features` for one site on one day. A site is flagged
on a day when any enabled rule has held for `persistence_days` days in a row. The
baseline is the same machinery with only the "no orders" rule switched on.

The detector reads only tracker tables. Its settings for each development run are in
`runs/detector_runs.yaml`.
"""

from __future__ import annotations

import copy

import duckdb

# Rule name -> (SQL condition template, plain-English reason template).
RULES = {
    "no_orders": (
        "live_known AND days_since_order >= {days}",
        "No orders for {days}+ days",
    ),
    "low_rate": (
        "{rate_column} < {below} AND days_live >= {min_days_live}",
        "Ordering below {below_pct} of {rate_basis} over 28 days",
    ),
    "order_drop": (
        "{trend_column} < {below} AND days_live >= {min_days_live}",
        "Orders in the last 14 days below {below_pct} of the site's own recent rate",
    ),
    "login_drop": (
        "login_trend < {below} AND days_live >= {min_days_live}",
        "Logins in the last 14 days below {below_pct} of the site's own recent rate",
    ),
    "champion_gone": (
        "live_known AND champion_login_days_prev28 >= {min_prev_days}"
        " AND champion_login_days_14d = 0",
        "Most active user has not logged in for 14 days",
    ),
    "ticket_burst": (
        "high_tickets_14d >= {high_min}",
        "{high_min}+ high-severity tickets in 14 days",
    ),
    "billing_tickets": (
        "billing_tickets_14d >= {min}",
        "Billing ticket raised",
    ),
    "group_billing": (
        "live_known AND group_billing_sites_14d >= {min_sites}{share_clause}",
        "Billing tickets at {min_sites}+ sites of the same group in 14 days{share_reason}",
    ),
    "onboarding_stuck": (
        "NOT live_known AND days_since_milestone >= {days}{plan_clause}",
        "No onboarding progress for {days}+ days{plan_reason}",
    ),
    "integration_open": (
        "NOT live_known AND oldest_open_integration_days >= {days}",
        "Integration ticket open {days}+ days before go-live",
    ),
}

# Rules a recent `notice` ticket (a planned closure) switches off.
NOTICE_SUPPRESSES = ("no_orders", "low_rate", "order_drop", "login_drop")


def deep_merge(base: dict, changes: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in changes.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _fill(rule: str, settings: dict) -> tuple[str, str]:
    cond, reason = RULES[rule]
    values = {k: v for k, v in settings.items() if k not in ("enabled", "persistence_days")}
    values.setdefault("min_days_live", 0)  # settling period after go-live; 0 = none
    if "below" in values:
        values["below_pct"] = f"{values['below']:.0%}"
    if rule == "low_rate":
        market = values.get("vs_market", False)
        values["rate_column"] = "rate_vs_market" if market else "rate_vs_expected"
        values["rate_basis"] = (
            "the usual level for its size, allowing for season" if market else "expected"
        )
    if rule == "onboarding_stuck":
        # past_plan: null means the planned go-live date plays no part.
        past = values.get("past_plan")
        values["plan_clause"] = "" if past is None else f" AND days_past_plan >= {past}"
        values["plan_reason"] = "" if past is None else " and past planned go-live"
    if rule == "group_billing":
        share = values.get("min_share")
        values["share_clause"] = (
            "" if share is None else f" AND group_billing_sites_14d >= {share} * group_live_sites"
        )
        values["share_reason"] = "" if share is None else f" (at least {share:.0%} of its sites)"
    if rule == "order_drop":
        market = values.get("vs_market", False)
        values["trend_column"] = "order_trend_vs_market" if market else "order_trend"
    cond, reason = cond.format(**values), reason.format(**values)
    if rule == "low_rate" and "min_expected_weekly" in values:
        # Too few expected orders make a 28-day rate mostly noise.
        cond += f" AND expected_weekly_orders >= {values['min_expected_weekly']}"
    if rule == "low_rate" and "and_trend_below" in values:
        # Also require a fall against the site's own recent ordering.
        cond += f" AND order_trend_vs_market < {values['and_trend_below']}"
        reason += f", and below {values['and_trend_below']:.0%} of its own recent rate"
    return cond, reason


def enabled_rules(params: dict) -> dict[str, tuple[str, str]]:
    return {
        name: _fill(name, settings)
        for name, settings in params.get("rules", {}).items()
        if settings.get("enabled")
    }


def flag_sql(params: dict) -> str:
    rules = enabled_rules(params)
    if not rules:
        raise ValueError("no rules enabled")
    default_n = int(params.get("persistence_days", 1))
    # A rule's own persistence_days overrides the default.
    n_of = {name: int(params["rules"][name].get("persistence_days", default_n)) for name in rules}
    suppress = params.get("notice_suppresses", False)
    # True means the default list; a list names the rules a notice ticket switches off.
    suppressed = NOTICE_SUPPRESSES if suppress is True else tuple(suppress or ())
    # A complete silence (no logins, no orders) of `days` or more in the last 28 days looks
    # like a closure or a broken data feed, not a stall: it switches off the listed rules.
    silence = params.get("silence_suppresses")
    cols, holds = [], []
    for name, (cond, _) in rules.items():
        c = f"coalesce({cond}, FALSE)"
        if name in suppressed:
            c = f"({c} AND notice_tickets_28d = 0)"
        if silence and name in silence.get("rules", ()):
            c = f"({c} AND coalesce(longest_silence_28d, 0) < {int(silence['days'])})"
        cols.append(f"{c} AS r_{name}")
        n = n_of[name]
        holds.append(
            f"(sum(CAST(r_{name} AS INT)) OVER (PARTITION BY site_id ORDER BY day "
            f"ROWS BETWEEN {n - 1} PRECEDING AND CURRENT ROW) = {n}) AS h_{name}"
        )
    reasons = ", ".join(
        f"CASE WHEN h_{name} THEN '{_sql_text(reason)}' END" for name, (_, reason) in rules.items()
    )
    any_hold = " OR ".join(f"h_{name}" for name in rules)
    return f"""
CREATE OR REPLACE TABLE site_day_flags AS
WITH cond AS (
    SELECT site_id, day, group_id, {", ".join(cols)}
    FROM site_day_features
),
held AS (
    SELECT site_id, day, group_id, {", ".join(holds)}
    FROM cond
)
SELECT site_id, day, group_id, list_filter([{reasons}], x -> x IS NOT NULL) AS reasons
FROM held
WHERE {any_hold}
ORDER BY site_id, day;
"""


def run_detector(con: duckdb.DuckDBPyConnection, params: dict) -> duckdb.DuckDBPyConnection:
    """Create `site_day_flags` (site_id, day, group_id, reasons) for every flagged site-day."""
    con.execute(flag_sql(params))
    return con


def first_flags(con) -> dict[str, tuple]:
    """site_id -> (first flag day, reasons on that day)."""
    rows = con.execute(
        "SELECT site_id, min(day), arg_min(reasons, day) FROM site_day_flags GROUP BY site_id"
    ).fetchall()
    return {site: (day, reasons) for site, day, reasons in rows}


def _sql_text(text: str) -> str:
    return text.replace("'", "''")
