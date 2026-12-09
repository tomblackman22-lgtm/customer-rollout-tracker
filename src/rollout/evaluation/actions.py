"""Measuring the daily action list.

- `measure_rule_precision()` measures, on the **development** seeds, the share of each
  rule's flag days that were right (`results/action_rule_precision.json`). It was used
  once to decide whether to weight rules in the ranking; every rule came out between 97%
  and 100%, so the ranking does not weight them (docs/ACTIONS.md).
- `evaluate()` builds the action lists on the **held-out** seeds, and on the development
  seeds for comparison, and reports how flagged sites sit in each owner's list. It writes
  `results/actions_evaluation.json`.

A flag day is **right** if the site has stalled by then or stalls within the next 60 days
(`config.yaml` `scoring.earliest_useful_days`): a site that stalled months ago still needs
action, so it counts. This differs from the detector's caught-in-time window, which also
requires the stall to be no more than 28 days old; see docs/ACTIONS.md. Sites the stall
definition leaves undecided are left out of every rate.
"""

from __future__ import annotations

import datetime as dt
import json
import statistics

import duckdb

from rollout.config import load_config, repo_path
from rollout.evaluation.devruns import features_con, frozen_params
from rollout.groundtruth import read_truth
from rollout.tracker.actions import build_actions
from rollout.tracker.detect import enabled_rules, run_detector

PRECISION_RESULT = "results/action_rule_precision.json"
RESULT = "results/actions_evaluation.json"
TOP = 10
HEAD = 3  # "top of the list" for the ranking-quality check
# The action list's order, and two simpler orders to compare it with.
ORDERINGS = ("action_list", "size_only", "site_code")


def tracker_con(seed: int) -> duckdb.DuckDBPyConnection:
    """Features plus the site and owner tables, from the seed's warehouse."""
    con = features_con(seed)
    db = repo_path(load_config()["paths_tracker"]["warehouse"]) / f"seed_{seed}.duckdb"
    con.execute(f"ATTACH '{db.as_posix()}' AS w (READ_ONLY)")
    con.execute("CREATE TABLE stg_sites AS SELECT * FROM w.stg_sites")
    con.execute("CREATE TABLE raw_owners AS SELECT * FROM w.raw_owners")
    con.execute("DETACH w")
    return con


def _right(sites: dict, site_id: str, day: dt.date) -> bool | None:
    site = sites[site_id]
    if site["stalls"] is None:
        return None
    if not site["stalls"]:
        return False
    ahead = load_config()["scoring"]["earliest_useful_days"]
    return dt.date.fromisoformat(site["stall_date"]) <= day + dt.timedelta(days=ahead)


def measure_rule_precision(seeds: list[int] | None = None) -> dict:
    """Per-rule share of right flag days on the development seeds."""
    cfg = load_config()
    seeds = seeds or cfg["generator"]["dev_seeds"]
    params = frozen_params()
    reason_to_rule = {reason: name for name, (_, reason) in enabled_rules(params).items()}
    counts = {name: [0, 0] for name in reason_to_rule.values()}  # right, decided
    for seed in seeds:
        sites = {s["site_id"]: s for s in read_truth(seed)["sites"]}
        con = features_con(seed)
        run_detector(con, params)
        for site_id, day, reasons in con.execute(
            "SELECT site_id, day, reasons FROM site_day_flags"
        ).fetchall():
            right = _right(sites, site_id, day)
            if right is None:
                continue
            for reason in reasons:
                c = counts[reason_to_rule[reason]]
                c[0] += int(right)
                c[1] += 1
        con.close()
    out = {
        "seeds": seeds,
        "run": cfg["detector"]["frozen_run"],
        "rules": {
            name: {
                "right_flag_days": r,
                "flag_days": n,
                "precision": round(r / n, 4) if n else None,
            }
            for name, (r, n) in sorted(counts.items())
        },
    }
    path = repo_path(PRECISION_RESULT)
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out


def _orderings(items: list[dict]) -> dict[str, list[dict]]:
    return {
        "action_list": sorted(items, key=lambda i: i["rank"]),
        "size_only": sorted(items, key=lambda i: (-i["expected_weekly_orders"], i["site_id"])),
        "site_code": sorted(items, key=lambda i: i["site_id"]),
    }


def evaluate_seed(seed: int) -> dict:
    params = frozen_params()
    sites = {s["site_id"]: s for s in read_truth(seed)["sites"]}
    con = tracker_con(seed)
    run_detector(con, params)
    build_actions(con, params)
    cur = con.execute("SELECT * FROM owner_actions")
    cols = [c[0] for c in cur.description]
    rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    con.close()

    by_day: dict[tuple, list[dict]] = {}
    for r in rows:
        r["right"] = _right(sites, r["site_id"], r["day"])
        by_day.setdefault((r["owner_id"], r["day"]), []).append(r)
    lengths = [len(v) for v in by_day.values()]
    new = [r for r in rows if r["new_flag"]]
    fresh = [r for r in rows if r["new_this_week"]]

    # Real problems on the day they are first flagged: are they near the top that day?
    first_real: dict[str, list[int]] = {k: [0, 0] for k in ORDERINGS}
    for items in by_day.values():
        for name, ordered in _orderings(items).items():
            for pos, i in enumerate(ordered, start=1):
                if i["new_flag"] and i["right"]:
                    first_real[name][0] += int(pos <= HEAD)
                    first_real[name][1] += 1

    head: dict[str, list[int]] = {k: [0, 0] for k in ORDERINGS}
    whole = [0, 0]
    for items in by_day.values():
        if len(items) <= HEAD:
            continue
        decided = [i for i in items if i["right"] is not None]
        whole[0] += sum(i["right"] for i in decided)
        whole[1] += len(decided)
        for name, ordered in _orderings(items).items():
            top = [i for i in ordered[:HEAD] if i["right"] is not None]
            head[name][0] += sum(i["right"] for i in top)
            head[name][1] += len(top)

    def share(a: int, b: int):
        return round(a / b, 4) if b else None

    return {
        "seed": seed,
        "flagged_site_days": len(rows),
        "owner_days_with_actions": len(by_day),
        "list_length_median": statistics.median(lengths) if lengths else None,
        "list_length_max": max(lengths) if lengths else None,
        "owner_days_over_ten": sum(n > TOP for n in lengths),
        "top_ten_share": share(sum(r["rank"] <= TOP for r in rows), len(rows)),
        "top_ten_share_new_flags": share(sum(r["rank"] <= TOP for r in new), len(new)),
        "new_this_week_share": share(len(fresh), len(rows)),
        "long_list_days": sum(n > HEAD for n in lengths),
        "right_share_long_lists": share(*whole),
        "right_share_top3": {k: share(*v) for k, v in head.items()},
        "new_real_in_top3": {k: share(*v) for k, v in first_real.items()},
    }


def _spread(per_seed: list[dict], key: str, sub: str | None = None) -> dict:
    vals = [p[key][sub] if sub else p[key] for p in per_seed]
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"mean": None, "min": None, "max": None}
    return {"mean": round(statistics.fmean(vals), 4), "min": min(vals), "max": max(vals)}


def evaluate_set(seeds: list[int]) -> dict:
    per_seed = [evaluate_seed(s) for s in seeds]
    keys = [
        "top_ten_share",
        "top_ten_share_new_flags",
        "new_this_week_share",
        "list_length_median",
        "list_length_max",
        "right_share_long_lists",
    ]
    across = {k: _spread(per_seed, k) for k in keys}
    for name in ORDERINGS:
        across[f"right_share_top3_{name}"] = _spread(per_seed, "right_share_top3", name)
        across[f"new_real_in_top3_{name}"] = _spread(per_seed, "new_real_in_top3", name)
    across["owner_days_over_ten"] = sum(p["owner_days_over_ten"] for p in per_seed)
    across["owner_days_with_actions"] = sum(p["owner_days_with_actions"] for p in per_seed)
    across["long_list_days"] = sum(p["long_list_days"] for p in per_seed)
    return {"seeds": seeds, "across_seeds": across, "per_seed": per_seed}


def evaluate(out_path: str | None = RESULT) -> dict:
    cfg = load_config()
    out = {
        "run": cfg["detector"]["frozen_run"],
        "top": TOP,
        "head": HEAD,
        "heldout": evaluate_set(cfg["generator"]["heldout_seeds"]),
        "development": evaluate_set(cfg["generator"]["dev_seeds"]),
    }
    if out_path:
        path = repo_path(out_path)
        text = json.dumps(out, indent=1, default=str) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")
    return out
