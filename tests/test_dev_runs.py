"""The development run log: every run is planned, logged and has its results file."""

from __future__ import annotations

import json

from rollout.config import load_config, repo_path
from rollout.evaluation.devruns import RESULTS_DIR, frozen_params, load_runs


def test_every_run_is_described_before_it_ran():
    runs = load_runs()
    ids = [r["id"] for r in runs]
    assert ids == [f"r{i:02d}" for i in range(len(runs))]
    for r in runs:
        assert r["change"].strip() and r["expect"].strip(), r["id"]


def test_every_logged_run_has_a_results_file_with_its_settings():
    for r in load_runs():
        path = repo_path(RESULTS_DIR) / f"{r['id']}.json"
        assert path.exists(), r["id"]
        logged = json.loads(path.read_text(encoding="utf-8"))
        assert logged["params"] == r["params"], r["id"]
        assert logged["seeds"] == load_config()["generator"]["dev_seeds"]


def test_frozen_detector_is_a_logged_run():
    cfg = load_config()["detector"]
    assert frozen_params() == frozen_params(cfg["frozen_run"])
    assert frozen_params(cfg["baseline_run"])["rules"] == {
        "no_orders": {"enabled": True, "days": 14}
    }
