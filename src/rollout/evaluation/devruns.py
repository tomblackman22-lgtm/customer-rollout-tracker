"""Development runs of the detector, one change at a time, each logged to its own file.

`runs/detector_runs.yaml` lists the runs in order. Each run's settings are the previous
run's settings with that run's `set` applied, so each run differs from the one before in
the single respect its `change` describes. Results go to `results/dev_runs/<id>.json`, and
`results/dev_runs/summary.json` lists every logged run.
"""

from __future__ import annotations

import json

import duckdb
import yaml

from rollout.config import load_config, repo_path
from rollout.evaluation.score import across, score_seed
from rollout.groundtruth import read_truth
from rollout.tracker.detect import deep_merge, first_flags, run_detector

RUNS_FILE = "runs/detector_runs.yaml"
RESULTS_DIR = "results/dev_runs"


def load_runs() -> list[dict]:
    runs = yaml.safe_load(repo_path(RUNS_FILE).read_text(encoding="utf-8"))
    params: dict = {}
    out = []
    for run in runs:
        params = deep_merge(params, run.get("set", {}))
        out.append(run | {"params": params})
    return out


def features_con(seed: int) -> duckdb.DuckDBPyConnection:
    """An in-memory copy of one seed's features, from the warehouse built by `rollout models`."""
    db = repo_path(load_config()["paths_tracker"]["warehouse"]) / f"seed_{seed}.duckdb"
    if not db.exists():
        raise FileNotFoundError(f"{db} missing: run `rollout models` first")
    con = duckdb.connect()
    con.execute(f"ATTACH '{db.as_posix()}' AS w (READ_ONLY)")
    con.execute("CREATE TABLE site_day_features AS SELECT * FROM w.site_day_features")
    con.execute("DETACH w")
    return con


def evaluate_run(run: dict, seeds: list[int], cons: dict) -> dict:
    per_seed = []
    for seed in seeds:
        if seed not in cons:
            cons[seed] = features_con(seed)
        con = cons[seed]
        run_detector(con, run["params"])
        result = score_seed(read_truth(seed), first_flags(con))
        per_seed.append({"seed": seed} | result)
    return {
        "id": run["id"],
        "change": run["change"],
        "expect": run.get("expect"),
        "params": run["params"],
        "seeds": seeds,
        "across_seeds": across(per_seed),
        "per_seed": per_seed,
    }


def write_result(result: dict) -> None:
    folder = repo_path(RESULTS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, indent=1, default=str) + "\n"
    (folder / f"{result['id']}.json").write_text(text, encoding="utf-8", newline="\n")
    write_summary()


def write_summary() -> None:
    folder = repo_path(RESULTS_DIR)
    order = [r["id"] for r in load_runs()]
    rows = []
    for run_id in order:
        path = folder / f"{run_id}.json"
        if not path.exists():
            continue
        r = json.loads(path.read_text(encoding="utf-8"))
        a = r["across_seeds"]
        rows.append(
            {
                "id": r["id"],
                "change": r["change"],
                "recall": a["recall"],
                "precision": a["precision"],
                "median_warning_days": a["median_warning_days"],
                "flagged_sites": a["flagged_sites"],
            }
        )
    text = json.dumps({"runs": rows}, indent=1) + "\n"
    (folder / "summary.json").write_text(text, encoding="utf-8", newline="\n")


def frozen_params(run_id: str | None = None) -> dict:
    """Settings of a logged run; by default the frozen detector named in config."""
    run_id = run_id or load_config()["detector"]["frozen_run"]
    for run in load_runs():
        if run["id"] == run_id:
            return run["params"]
    raise KeyError(run_id)


def write_comparison() -> dict | None:
    """Baseline against the frozen detector on the dev seeds: results/dev_evaluation.json."""
    import statistics

    cfg = load_config()
    folder = repo_path(RESULTS_DIR)
    ids = cfg["detector"]["baseline_run"], cfg["detector"]["frozen_run"]
    paths = [folder / f"{i}.json" for i in ids]
    if not all(p.exists() for p in paths):
        return None
    base, det = (json.loads(p.read_text(encoding="utf-8")) for p in paths)
    h = cfg["hypotheses"]
    per_seed = []
    for b, d in zip(base["per_seed"], det["per_seed"], strict=True):
        both = {c["site_id"]: c["warning_days"] for c in b["caught_sites"]}
        paired = [
            c["warning_days"] - both[c["site_id"]]
            for c in d["caught_sites"]
            if c["site_id"] in both
        ]
        per_seed.append(
            {
                "seed": b["seed"],
                "baseline_recall": b["recall"],
                "baseline_precision": b["precision"],
                "baseline_median_warning_days": b["median_warning_days"],
                "detector_recall": d["recall"],
                "detector_precision": d["precision"],
                "detector_median_warning_days": d["median_warning_days"],
                "extra_warning_days": d["median_warning_days"] - b["median_warning_days"],
                "sites_caught_by_both": len(paired),
                "median_extra_warning_same_sites": (statistics.median(paired) if paired else None),
            }
        )

    def spread(key):
        vals = [p[key] for p in per_seed if p[key] is not None]
        return {"mean": round(statistics.fmean(vals), 4), "min": min(vals), "max": max(vals)}

    keys = [k for k in per_seed[0] if k != "seed"]
    across_seeds = {k: spread(k) for k in keys}
    out = {
        "data": "development seeds (the detector was tuned on these; not the test)",
        "baseline_run": ids[0],
        "detector_run": ids[1],
        "targets": {
            "recall_min": h["h1"]["recall_min"],
            "precision_min": h["h1"]["precision_min"],
            "extra_warning_days_min": h["h2"]["lead_days_min"],
        },
        "met_on_dev": {
            "h1_recall": across_seeds["detector_recall"]["mean"] >= h["h1"]["recall_min"],
            "h1_precision": across_seeds["detector_precision"]["mean"] >= h["h1"]["precision_min"],
            "h2": across_seeds["extra_warning_days"]["mean"] >= h["h2"]["lead_days_min"],
        },
        "across_seeds": across_seeds,
        "per_seed": per_seed,
    }
    path = folder.parent / "dev_evaluation.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out
