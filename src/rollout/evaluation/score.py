"""Scoring a set of first flags against ground truth, as defined in docs/EVALUATION.md.

A stalling site is caught if its first flag falls between `earliest_useful_days` before and
`latest_useful_days` after its stall date. Undecided sites (stalls is null) are left out.
The counting unit is the site.
"""

from __future__ import annotations

import datetime as dt
import statistics

from rollout.config import load_config


def score_seed(truth: dict, first: dict[str, tuple]) -> dict:
    sc = load_config()["scoring"]
    early, late = sc["earliest_useful_days"], sc["latest_useful_days"]
    sites = truth["sites"]
    stalling, caught, flagged, correct = [], [], [], []
    warnings, missed, false_alarms, too_early, caught_cases = [], [], [], [], []
    for s in sites:
        if s["stalls"] is None:
            continue
        sid = s["site_id"]
        flag = first.get(sid)
        if s["stalls"]:
            stalling.append(sid)
            stall = dt.date.fromisoformat(s["stall_date"])
            if flag is not None:
                flagged.append(sid)
                warning = (stall - flag[0]).days
                if -late <= warning <= early:
                    caught.append(sid)
                    correct.append(sid)
                    warnings.append(warning)
                    caught_cases.append(_case(s, flag, warning))
                    continue
                if warning > early:
                    too_early.append(_case(s, flag, warning))
            missed.append(_case(s, flag, None if flag is None else (stall - flag[0]).days))
        elif flag is not None:
            flagged.append(sid)
            false_alarms.append(_case(s, flag, None))
    return {
        "stalling_sites": len(stalling),
        "caught": len(caught),
        "flagged_sites": len(flagged),
        "correct_flags": len(correct),
        "recall": _div(len(caught), len(stalling)),
        "precision": _div(len(correct), len(flagged)),
        "median_warning_days": statistics.median(warnings) if warnings else None,
        "warning_days": sorted(warnings),
        "caught_sites": caught_cases,
        "missed": missed,
        "false_alarms": false_alarms,
        "flagged_too_early": len(too_early),
    }


def _div(a: int, b: int):
    return None if b == 0 else round(a / b, 4)


def _case(s: dict, flag: tuple | None, warning: int | None) -> dict:
    return {
        "site_id": s["site_id"],
        "scenario": s["scenario"],
        "stall_date": s["stall_date"],
        "first_flag": None if flag is None else flag[0].isoformat(),
        "first_reasons": None if flag is None else list(flag[1]),
        "warning_days": warning,
    }


def across(per_seed: list[dict]) -> dict:
    out = {}
    for key in ("recall", "precision", "median_warning_days", "caught", "flagged_sites"):
        vals = [p[key] for p in per_seed if p[key] is not None]
        out[key] = {
            "mean": round(statistics.fmean(vals), 4) if vals else None,
            "min": min(vals) if vals else None,
            "max": max(vals) if vals else None,
        }
    pooled = [w for p in per_seed for w in p["warning_days"]]
    out["pooled_median_warning_days"] = statistics.median(pooled) if pooled else None
    out["median_warning_by_scenario"] = _median_by(p["caught_sites"] for p in per_seed)
    out["missed_by_scenario"] = _count(p["missed"] for p in per_seed)
    out["false_alarms_by_scenario"] = _count(p["false_alarms"] for p in per_seed)
    return out


def _count(groups) -> dict:
    counts: dict[str, int] = {}
    for g in groups:
        for case in g:
            counts[case["scenario"]] = counts.get(case["scenario"], 0) + 1
    return dict(sorted(counts.items()))


def _median_by(groups) -> dict:
    by: dict[str, list[int]] = {}
    for g in groups:
        for case in g:
            by.setdefault(case["scenario"], []).append(case["warning_days"])
    return {k: statistics.median(v) for k, v in sorted(by.items())}
