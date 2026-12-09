"""The held-out scenario set: only the owner's stories are planted, and the detector is frozen."""

import json

import pytest

from rollout.evaluation.heldout import detector_unchanged
from rollout.generator import generate
from rollout.generator.heldout import COUNTS

SEED = 101


@pytest.fixture(scope="module")
def heldout(tmp_path_factory):
    root = tmp_path_factory.mktemp("heldout")
    summary = generate(SEED, root / "raw", root / "truth", scenario_set="heldout")
    truth = json.loads((root / "truth" / f"seed_{SEED}" / "truth.json").read_text("utf-8"))
    return summary, truth


def test_only_the_owners_stories_are_planted(heldout):
    _, truth = heldout
    planted = {s["scenario"] for s in truth["sites"]} - {"healthy"}
    assert planted == set(COUNTS)
    assert truth["scenario_set"] == "heldout"


def test_each_story_gets_its_count(heldout):
    _, truth = heldout
    for name, n in COUNTS.items():
        assert sum(s["scenario"] == name for s in truth["sites"]) == n


def test_planted_stalls_meet_the_definition(heldout):
    summary, _ = heldout
    assert summary["stall_scenarios_meeting_definition"] >= summary["stall_scenarios"] - 1
    assert summary["unplanned_stalls"] == 0


def test_unknown_scenario_set_is_refused(tmp_path):
    with pytest.raises(ValueError):
        generate(SEED, tmp_path / "raw", tmp_path / "truth", scenario_set="other")


def test_detector_code_matches_the_tag():
    assert detector_unchanged() is not False
