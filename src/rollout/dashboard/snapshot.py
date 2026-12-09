"""The tracker's view of one sample week, saved to `results/dashboard.json` for the dashboard.

The sample is the week the sample weekly review covers: the last week of the full review
run (seed and week read from `results/review_full.json`). Everything here is what the
tracker would have shown on that week's Sunday: the site list with each site's stage, the
at-risk list, every owner's action list for the day, and the weekly review with the summary
that passed the number check (or the template if none did).

This module is tracker-side: it reads the generated raw data through the tracker's own
loader and the stored model replies in `runs/`, never the generator's answer key
(tests/test_truth_isolation.py checks it).
"""

from __future__ import annotations

import datetime as dt
import json

from rollout.config import repo_path
from rollout.resumable import ResumableRun
from rollout.review.check import check
from rollout.review.figures import week_con, weekly_figures
from rollout.review.summary import choose

OUT = "results/dashboard.json"

# The order sites are listed in, and the words shown for each stage.
STAGES = ("Onboarding, past planned go-live", "Onboarding", "Live", "Not yet contracted")


def _rows(con, sql: str, params: list) -> list[dict]:
    cur = con.execute(sql, params)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def site_list(con, week_start: dt.date) -> list[dict]:
    end = week_start + dt.timedelta(days=6)
    rows = _rows(
        con,
        """
SELECT s.site_id, g.name AS group_name, o.name AS owner, s.contract_signed, s.go_live,
    s.planned_go_live, s.expected_weekly_orders,
    coalesce(w.orders, 0) AS orders_this_week, coalesce(w.weekly_active, FALSE) AS active,
    a.reasons[1] AS flag_reason, a.flagged_since
FROM site_status AS s
JOIN raw_groups AS g USING (group_id)
LEFT JOIN raw_owners AS o USING (owner_id)
LEFT JOIN site_weeks AS w ON w.site_id = s.site_id AND w.week_start = ?
LEFT JOIN owner_actions AS a ON a.site_id = s.site_id AND a.day = ?
ORDER BY s.site_id
""",
        [week_start, end],
    )
    out = []
    for r in rows:
        if r["contract_signed"] is None or r["contract_signed"] > end:
            stage = STAGES[3]
        elif r["go_live"] is not None and r["go_live"] <= end:
            stage = STAGES[2]
        elif r["planned_go_live"] < end:
            stage = STAGES[0]
        else:
            stage = STAGES[1]
        live = stage == STAGES[2]
        out.append(
            {
                "site": r["site_id"],
                "group": r["group_name"],
                "owner": r["owner"],
                "stage": stage,
                "live_since": r["go_live"].isoformat() if live else None,
                "planned_go_live": None if live else r["planned_go_live"].isoformat(),
                "weekly_active": bool(r["active"]) if live else None,
                "orders_this_week": r["orders_this_week"],
                "expected_weekly_orders": r["expected_weekly_orders"],
                "flagged": r["flag_reason"] is not None,
                "flag_reason": r["flag_reason"],
                "flagged_since": r["flagged_since"].isoformat() if r["flagged_since"] else None,
            }
        )
    return out


def action_lists(con, day: dt.date) -> list[dict]:
    """Every owner's ranked list for `day`, longest list first."""
    items = _rows(
        con,
        "SELECT owner_id, owner_name, rank, site_id, new_flag, new_this_week, flagged_since, "
        "reasons, expected_weekly_orders, next_step FROM owner_actions WHERE day = ? "
        "ORDER BY owner_id, rank",
        [day],
    )
    owners: dict[str, dict] = {}
    for i in items:
        o = owners.setdefault(i["owner_id"], {"owner": i["owner_name"], "items": []})
        if i["new_flag"]:
            when = "new today"
        elif i["new_this_week"]:
            when = "new this week"
        else:
            when = "flagged earlier"
        o["items"].append(
            {
                "rank": i["rank"],
                "site": i["site_id"],
                "when": when,
                "flagged_since": i["flagged_since"].isoformat(),
                "reasons": list(i["reasons"]),
                "expected_weekly_orders": i["expected_weekly_orders"],
                "next_step": i["next_step"],
            }
        )
    lists = list(owners.values())
    lists.sort(key=lambda o: -len(o["items"]))  # stable: ties stay in owner order
    return lists


def build_snapshot(params: dict) -> dict:
    """`params`: the frozen detector's settings, passed in by the caller."""
    full = json.loads(repo_path("results/review_full.json").read_text(encoding="utf-8"))
    seed = full["seed"]
    week = dt.date.fromisoformat(full["weeks"][-1])
    day = week + dt.timedelta(days=6)

    con = week_con(seed, day, params)
    review = weekly_figures(con, week)
    sites = site_list(con, week)
    lists = action_lists(con, day)
    con.close()

    store = ResumableRun(repo_path("runs/review_full.jsonl"))
    stored = store.results.get(f"run1/{week.isoformat()}")
    if stored is not None:  # re-check with the current checker, as the evaluation does
        stored = stored | {"check": check(stored["text"], review)}
    summary, source = choose(review, stored)

    stage_counts = [
        {"stage": s, "sites": sum(x["stage"] == s for x in sites)}
        for s in STAGES
        if any(x["stage"] == s for x in sites)
    ]
    return {
        "seed": seed,
        "week_start": week.isoformat(),
        "day": day.isoformat(),
        "detector_run": full["detector_run"],
        "sites_total": len(sites),
        "stage_counts": stage_counts,
        "sites": sites,
        "action_owner": lists[0]["owner"] if lists else None,
        "action_lists": [{"owner": o["owner"], "items": len(o["items"])} for o in lists],
        "actions": lists[0]["items"] if lists else [],
        "review": review,
        "summary": summary,
        "summary_source": source,
    }


def write_snapshot(params: dict) -> dict:
    snap = build_snapshot(params)
    path = repo_path(OUT)
    path.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8", newline="\n")
    return snap
