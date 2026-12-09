"""The held-out test: the frozen detector and the baseline, once each, on the held-out seeds.

One command (`rollout evaluate-heldout`) generates the held-out seeds from the owner's
stories, builds the SQL models, runs the baseline and the frozen detector with the settings
logged in `runs/detector_runs.yaml`, scores both against the ground truth and writes
`results/heldout_evaluation.json`. Everything is deterministic, so running it again gives the
same file; nothing in the detector is tuned on these results.
"""

from __future__ import annotations

import json
import statistics
import subprocess

import duckdb

from rollout.config import load_config, repo_path
from rollout.evaluation.devruns import features_con, frozen_params
from rollout.evaluation.score import across, score_seed
from rollout.generator import generate
from rollout.groundtruth import read_truth
from rollout.tracker.detect import first_flags, run_detector
from rollout.tracker.load import load_raw, raw_dir
from rollout.tracker.models import build_models

RESULT = "results/heldout_evaluation.json"
FROZEN_PATHS = ["src/rollout/tracker", "runs/detector_runs.yaml"]


def detector_unchanged(tag: str = "detector-v1") -> bool | None:
    """True if the tracker code and run settings match the tag; None if git can't tell."""
    try:
        out = subprocess.run(
            ["git", "diff", "--quiet", tag, "--", *FROZEN_PATHS],
            cwd=repo_path("."),
            capture_output=True,
        )
        # `git diff` ignores untracked files, so a new file in a frozen folder needs its own
        # check.
        extra = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "--", *FROZEN_PATHS],
            cwd=repo_path("."),
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    same = {0: True, 1: False}.get(out.returncode)
    if same is None or extra.returncode != 0:
        return None
    return same and not extra.stdout.strip()


def build(seed: int) -> None:
    generate(seed, scenario_set="heldout")
    warehouse = repo_path(load_config()["paths_tracker"]["warehouse"])
    warehouse.mkdir(parents=True, exist_ok=True)
    db = warehouse / f"seed_{seed}.duckdb"
    db.unlink(missing_ok=True)
    con = duckdb.connect(str(db))
    build_models(load_raw(raw_dir(seed), con))
    con.close()


def story_table(truths: dict, results: dict) -> dict:
    """Per planted story: sites, how many met the stall definition, caught, flagged."""
    out: dict[str, dict] = {}
    for seed, truth in truths.items():
        det = results[seed]
        caught = {c["site_id"] for c in det["caught_sites"]}
        flagged = {c["site_id"] for c in det["false_alarms"]} | caught
        flagged |= {m["site_id"] for m in det["missed"] if m["first_flag"] is not None}
        for s in truth["sites"]:
            if s["scenario"] == "healthy":
                continue
            key = s["scenario"]
            if key == "ho_champion_leaves" and not s["scenario_is_stall"]:
                key = "ho_champion_leaves_takeover"
            row = out.setdefault(key, {"sites": 0, "stalled": 0, "caught": 0, "flagged": 0})
            row["sites"] += 1
            row["stalled"] += bool(s["stalls"])
            row["caught"] += s["site_id"] in caught
            row["flagged"] += s["site_id"] in flagged
    return dict(sorted(out.items()))


def miss_summary(missed: list[dict], params: dict) -> dict:
    """Why the detector missed each stalled site, counted per story.

    never_flagged: no flag at all. too_late / too_early: flagged outside the useful window.
    below_size_cutoff: the site's contracted rate is under the ordering rule's
    `min_expected_weekly`, so that rule never looks at it. days_live_at_stall: days from
    go-live to the stall date, against the ordering rule's `min_days_live`.
    """
    import csv
    import datetime as dt

    cutoff = params["rules"]["low_rate"].get("min_expected_weekly", 0)
    sc = load_config()["scoring"]
    sites, go_live = {}, {}
    out: dict[str, dict] = {}
    for m in missed:
        seed = m["seed"]
        if seed not in sites:
            folder = raw_dir(seed)
            with open(folder / "sites.csv", encoding="utf-8") as f:
                sites[seed] = {r["site_id"]: r for r in csv.DictReader(f)}
            with open(folder / "milestones.csv", encoding="utf-8") as f:
                go_live[seed] = {}
                for r in csv.DictReader(f):  # earliest record wins over duplicates
                    if r["milestone"] == "go_live":
                        prev = go_live[seed].get(r["site_id"])
                        go_live[seed][r["site_id"]] = min(filter(None, [prev, r["occurred_on"]]))
        row = out.setdefault(
            m["scenario"],
            {
                "missed": 0,
                "never_flagged": 0,
                "too_late": 0,
                "too_early": 0,
                "below_size_cutoff": 0,
                "days_live_at_stall": [],
            },
        )
        row["missed"] += 1
        w = m["warning_days"]
        if m["first_flag"] is None:
            row["never_flagged"] += 1
        elif w < -sc["latest_useful_days"]:
            row["too_late"] += 1
        else:
            row["too_early"] += 1
        site = sites[seed][m["site_id"]]
        row["below_size_cutoff"] += int(site["expected_weekly_orders"]) < cutoff
        live = go_live[seed].get(m["site_id"])
        if live and m["stall_date"]:
            stall = dt.date.fromisoformat(m["stall_date"])
            row["days_live_at_stall"].append((stall - dt.date.fromisoformat(live[:10])).days)
    for row in out.values():
        days = row.pop("days_live_at_stall")
        row["median_days_live_at_stall"] = statistics.median(days) if days else None
    return dict(sorted(out.items()))


def run() -> dict:
    cfg = load_config()
    seeds = cfg["generator"]["heldout_seeds"]
    ids = cfg["detector"]["baseline_run"], cfg["detector"]["frozen_run"]
    unchanged = detector_unchanged()
    if unchanged is False:
        raise SystemExit("The tracker code or run settings differ from detector-v1; not running.")
    for seed in seeds:
        build(seed)
    truths = {seed: read_truth(seed) for seed in seeds}
    per_run: dict[str, dict[int, dict]] = {}
    for run_id in ids:
        params = frozen_params(run_id)
        per_run[run_id] = {}
        for seed in seeds:
            con = features_con(seed)
            run_detector(con, params)
            per_run[run_id][seed] = {"seed": seed} | score_seed(truths[seed], first_flags(con))
            con.close()
    base, det = (per_run[i] for i in ids)

    per_seed = []
    for seed in seeds:
        b, d = base[seed], det[seed]
        both = {c["site_id"]: c["warning_days"] for c in b["caught_sites"]}
        paired = [
            c["warning_days"] - both[c["site_id"]]
            for c in d["caught_sites"]
            if c["site_id"] in both
        ]
        extra = (
            None
            if d["median_warning_days"] is None or b["median_warning_days"] is None
            else d["median_warning_days"] - b["median_warning_days"]
        )
        per_seed.append(
            {
                "seed": seed,
                "stalling_sites": d["stalling_sites"],
                "baseline_recall": b["recall"],
                "baseline_precision": b["precision"],
                "baseline_median_warning_days": b["median_warning_days"],
                "detector_recall": d["recall"],
                "detector_precision": d["precision"],
                "detector_median_warning_days": d["median_warning_days"],
                "extra_warning_days": extra,
                "sites_caught_by_both": len(paired),
                "median_extra_warning_same_sites": statistics.median(paired) if paired else None,
            }
        )

    def spread(key):
        vals = [p[key] for p in per_seed if p[key] is not None]
        if not vals:
            return {"mean": None, "min": None, "max": None}
        return {"mean": round(statistics.fmean(vals), 4), "min": min(vals), "max": max(vals)}

    across_seeds = {k: spread(k) for k in per_seed[0] if k != "seed"}
    h = cfg["hypotheses"]
    targets = {
        "recall_min": h["h1"]["recall_min"],
        "precision_min": h["h1"]["precision_min"],
        "extra_warning_days_min": h["h2"]["lead_days_min"],
    }
    rec, prec = across_seeds["detector_recall"]["mean"], across_seeds["detector_precision"]["mean"]
    extra = across_seeds["extra_warning_days"]["mean"]
    out = {
        "data": "held-out seeds: the owner's eight stories, generated after the detector was "
        "frozen; run once",
        "seeds": seeds,
        "baseline_run": ids[0],
        "detector_run": ids[1],
        "detector_code_matches_tag": unchanged,
        "targets": targets,
        "verdict": {
            "h1_recall_met": rec is not None and rec >= targets["recall_min"],
            "h1_precision_met": prec is not None and prec >= targets["precision_min"],
            "h1_met": bool(
                rec is not None
                and prec is not None
                and rec >= targets["recall_min"]
                and prec >= targets["precision_min"]
            ),
            "h2_met": extra is not None and extra >= targets["extra_warning_days_min"],
        },
        "across_seeds": across_seeds,
        "baseline_detail": across(list(base.values())),
        "detector_detail": across(list(det.values())),
        "by_story": {
            "baseline": story_table(truths, base),
            "detector": story_table(truths, det),
        },
        "per_seed": per_seed,
        "why_missed": miss_summary(
            [m | {"seed": s} for s in seeds for m in det[s]["missed"]], frozen_params(ids[1])
        ),
        "detector_rules": {
            "low_rate_min_expected_weekly": frozen_params(ids[1])["rules"]["low_rate"][
                "min_expected_weekly"
            ],
            "low_rate_min_days_live": frozen_params(ids[1])["rules"]["low_rate"]["min_days_live"],
        },
        "detector_missed": [m | {"seed": s} for s in seeds for m in det[s]["missed"]],
        "detector_false_alarms": [f | {"seed": s} for s in seeds for f in det[s]["false_alarms"]],
    }
    path = repo_path(RESULT)
    path.write_text(json.dumps(out, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    return out
