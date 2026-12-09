"""Phase 1: the generator is deterministic, matches its schema and contains the planned mess."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from rollout.generator import generate
from rollout.generator.build import COLUMNS, STALL_SCENARIOS
from rollout.groundtruth import read_truth
from rollout.tracker.load import load_raw

SEED = 11


def all_bytes(*roots: Path) -> dict[str, bytes]:
    return {
        f"{i}/{p.relative_to(root).as_posix()}": p.read_bytes()
        for i, root in enumerate(roots)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    truth = tmp_path_factory.mktemp("truth")
    summary = generate(SEED, raw, truth)
    return raw, truth, summary


def test_same_seed_gives_identical_files(world, tmp_path):
    raw, truth, _ = world
    generate(SEED, tmp_path / "raw", tmp_path / "truth")
    first = all_bytes(raw, truth)
    second = all_bytes(tmp_path / "raw", tmp_path / "truth")
    assert first.keys() == second.keys()
    assert first == second


def test_different_seed_gives_different_data(world, tmp_path):
    raw, _, _ = world
    generate(SEED + 1, tmp_path / "raw", tmp_path / "truth")
    other = tmp_path / "raw" / f"seed_{SEED + 1}" / "orders.csv"
    assert (raw / f"seed_{SEED}" / "orders.csv").read_bytes() != other.read_bytes()


def test_files_match_the_documented_schema(world):
    raw, _, _ = world
    folder = raw / f"seed_{SEED}"
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, columns in COLUMNS.items():
        with open(folder / f"{name}.csv", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            assert next(reader) == columns
            assert sum(1 for _ in reader) == manifest["rows"][name]
    con = load_raw(folder)
    assert con.execute("select count(*) from raw_sites").fetchone()[0] == manifest["rows"]["sites"]


def test_world_has_the_briefed_shape(world):
    _, _, summary = world
    assert summary["groups"] == 25
    assert 330 <= summary["sites"] <= 470
    rows = summary["rows"]
    assert rows["owners"] == 5


def test_planned_stalls_meet_the_definition_and_others_rarely_do(world):
    # Labels come from the definition, not the scenario. Every planned stall must meet it.
    # A site without a planned stall can meet it by chance (for example a slow start that runs
    # into the Christmas dip); that is allowed, counted in the summary, but must stay rare.
    _, truth_root, summary = world
    truth = read_truth(SEED, truth_root)
    for site in truth["sites"]:
        if site["scenario"] in STALL_SCENARIOS:
            assert site["stalls"] is True, site
    assert summary["unplanned_stalls"] <= 3


def test_mess_is_present(world):
    raw, _, summary = world
    con = load_raw(raw / f"seed_{SEED}")
    dup_milestones = con.execute(
        "select count(*) from (select site_id, milestone from raw_milestones "
        "group by all having count(*) > 1)"
    ).fetchone()[0]
    dup_orders = con.execute(
        "select count(*) from (select order_id from raw_orders group by all having count(*) > 1)"
    ).fetchone()[0]
    late = con.execute(
        "select count(*) from raw_milestones where cast(recorded_at as date) > occurred_on + 3"
    ).fetchone()[0]
    ordering_without_go_live = con.execute(
        "select count(distinct o.site_id) from raw_orders o where o.site_id not in "
        "(select site_id from raw_milestones where milestone = 'go_live')"
    ).fetchone()[0]
    assert dup_milestones > 0 and dup_orders > 0 and late > 0
    assert ordering_without_go_live > 0
    assert summary["mess"]["order_hidden_by_gap"] > 0


def test_output_matches_hashes_recorded_on_another_platform(world):
    # tests/expected_seed11_sha256.json was written on Windows; CI checks it on Linux.
    raw, truth, _ = world
    expected = json.loads((Path(__file__).parent / "expected_seed11_sha256.json").read_text())
    actual = {}
    for label, root in (("raw", raw), ("truth", truth)):
        for p in sorted(root.rglob("*")):
            if p.is_file():
                key = f"{label}/{p.relative_to(root).as_posix()}"
                actual[key] = hashlib.sha256(p.read_bytes()).hexdigest()
                assert b"\r" not in p.read_bytes(), key
    assert actual == expected
