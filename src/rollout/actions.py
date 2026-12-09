"""The daily action list: for each owner and day, the flagged sites ranked, with a reason
and a suggested next step.

It reads only tracker tables (`site_day_flags` from the frozen detector, `stg_sites`,
`raw_owners`). It never reads ground truth (tests/test_truth_isolation.py checks it with the
tracker modules). It sits outside `rollout/tracker` because that folder is frozen at the
`detector-v1` tag.

Ranking, in plain terms (docs/ACTIONS.md):

1. Sites whose current run of flags began in the last 7 days come first ("new this
   week"), so a site flagged for months stays on the list without crowding out new
   problems.
2. Within each part, the site with the most orders at stake comes first: its expected
   weekly orders.
3. Ties go by site code.

When several rules flag a site, the reason and next step shown are those of the rule that
comes first in `RULE_ORDER`: the most specific cause first.
"""

from __future__ import annotations

import duckdb

from rollout.tracker.detect import enabled_rules

NEW_DAYS = 7  # a run of flags that began within this many days counts as new this week

# Most specific cause first. Its next step is the one shown.
RULE_ORDER = (
    "integration_open",
    "onboarding_stuck",
    "champion_gone",
    "ticket_burst",
    "group_billing",
    "billing_tickets",
    "login_drop",
    "no_orders",
    "order_drop",
    "low_rate",
)

NEXT_STEPS = {
    "integration_open": "Chase the integration ticket with support and agree a fix date.",
    "onboarding_stuck": "Book the next onboarding step with the site and agree a date.",
    "champion_gone": (
        "Check whether the lead user has left or moved role; agree a new lead and book "
        "their training."
    ),
    "ticket_burst": (
        "Go through the open high-severity tickets with support and give the site a fix date."
    ),
    "group_billing": (
        "Raise the billing problem once with the group's head office and support, not site by site."
    ),
    "billing_tickets": "Check the billing ticket with support and confirm the fix to the site.",
    "login_drop": (
        "Ask the site lead why users have stopped logging in, and offer a refresher session."
    ),
    "no_orders": "Call the site lead to find out why ordering has stopped.",
    "order_drop": "Call the site lead to ask what changed when orders fell.",
    "low_rate": (
        "Call the site lead to find out why ordering is low, and agree one change to try this week."
    ),
}


def rule_table(params: dict) -> list[tuple]:
    """(rule, reason text, priority, next step) for every enabled rule."""
    rows = []
    for name, (_, reason) in enabled_rules(params).items():
        rows.append((name, reason, RULE_ORDER.index(name), NEXT_STEPS[name]))
    return rows


def build_actions(con: duckdb.DuckDBPyConnection, params: dict) -> None:
    """Create `owner_actions`: one row per owner, day and flagged site, with its rank.

    Needs `site_day_flags` (run the detector first), `stg_sites` and `raw_owners`.
    """
    con.execute(
        "CREATE OR REPLACE TEMP TABLE action_rules "
        "(rule VARCHAR, reason VARCHAR, priority INT, next_step VARCHAR)"
    )
    con.executemany("INSERT INTO action_rules VALUES (?, ?, ?, ?)", rule_table(params))
    con.execute(
        f"""
CREATE OR REPLACE TABLE owner_actions AS
WITH exploded AS (
    SELECT f.site_id, f.day, unnest(f.reasons) AS reason
    FROM site_day_flags AS f
),
explained AS (
    SELECT e.site_id, e.day,
        arg_min(r.rule, r.priority) AS lead_rule,
        arg_min(r.next_step, r.priority) AS next_step,
        list(e.reason ORDER BY r.priority) AS reasons
    FROM exploded AS e
    JOIN action_rules AS r USING (reason)
    GROUP BY e.site_id, e.day
),
runs AS (
    SELECT *,
        coalesce(lag(day) OVER (PARTITION BY site_id ORDER BY day) <> day - 1, TRUE)
            AS new_flag
    FROM explained
),
episodes AS (
    SELECT *,
        sum(CAST(new_flag AS INT)) OVER (PARTITION BY site_id ORDER BY day) AS episode
    FROM runs
),
dated AS (
    SELECT e.*,
        min(e.day) OVER (PARTITION BY e.site_id, e.episode) AS flagged_since,
        s.owner_id, o.name AS owner_name, s.expected_weekly_orders
    FROM episodes AS e
    JOIN stg_sites AS s USING (site_id)
    LEFT JOIN raw_owners AS o USING (owner_id)
)
SELECT
    owner_id, owner_name, day,
    row_number() OVER (
        PARTITION BY owner_id, day
        ORDER BY day - flagged_since < {NEW_DAYS} DESC, expected_weekly_orders DESC, site_id
    ) AS rank,
    site_id, expected_weekly_orders, new_flag, flagged_since,
    day - flagged_since < {NEW_DAYS} AS new_this_week, lead_rule, reasons, next_step
FROM dated
ORDER BY owner_id, day, rank
"""
    )


def action_list(con: duckdb.DuckDBPyConnection, owner_id: str, day) -> list[dict]:
    """One owner's ranked list for one day, as dicts."""
    cur = con.execute(
        "SELECT * FROM owner_actions WHERE owner_id = ? AND day = ? ORDER BY rank",
        [owner_id, day],
    )
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def describe(item: dict) -> str:
    """One line for the owner: rank, site, why, what is at stake, what to do."""
    if item["new_flag"]:
        when = "new today"
    elif item["new_this_week"]:
        when = "new this week"
    else:
        when = f"flagged since {item['flagged_since']}"
    return (
        f"{item['rank']}. {item['site_id']} ({when}): {item['reasons'][0]}. "
        f"{item['expected_weekly_orders']} orders a week expected. {item['next_step']}"
    )
