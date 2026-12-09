"""The tracker never reads ground truth.

Two checks: a static one over every tracker module's source, and a run of the tracker's
loader with the truth folder deleted.
"""

from __future__ import annotations

import ast
import shutil
from pathlib import Path

import rollout.actions
import rollout.dashboard
import rollout.review
import rollout.tracker
from rollout.generator import generate
from rollout.tracker.load import load_raw
from rollout.tracker.models import build_models, sql_files

TRACKER = Path(rollout.tracker.__file__).parent
FORBIDDEN_MODULES = ("rollout.groundtruth", "rollout.generator", "rollout.evaluation")


def tracker_modules() -> list[Path]:
    # The action list, weekly review and dashboard are tracker-side but live outside the
    # folder frozen at detector-v1.
    review = sorted(Path(rollout.review.__file__).parent.rglob("*.py"))
    dashboard = sorted(Path(rollout.dashboard.__file__).parent.rglob("*.py"))
    return sorted(TRACKER.rglob("*.py")) + [Path(rollout.actions.__file__)] + review + dashboard


def test_there_are_tracker_modules_to_check():
    assert len(tracker_modules()) >= 2


def test_no_tracker_module_imports_truth_or_mentions_it():
    problems = []
    for path in tracker_modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                if name.startswith(FORBIDDEN_MODULES):
                    problems.append(f"{path.name}: imports {name}")
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and "truth" in node.value.lower()
                and not _is_docstring(tree, node)
            ):
                problems.append(f"{path.name}: string mentions truth: {node.value[:40]!r}")
    assert problems == []


def _is_docstring(tree: ast.AST, const: ast.Constant) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and body[0].value is const:
                return True
    return False


def test_tracker_loads_with_the_truth_folder_absent(tmp_path):
    raw, truth = tmp_path / "raw", tmp_path / "truth"
    generate(3, raw, truth)
    shutil.rmtree(truth)
    con = load_raw(raw / "seed_3")
    assert con.execute("select count(*) from raw_orders").fetchone()[0] > 0
    build_models(con)
    assert con.execute("select count(*) from site_metrics").fetchone()[0] > 0


def test_no_sql_model_mentions_truth():
    assert sql_files()
    problems = [p.name for p in sql_files() if "truth" in p.read_text(encoding="utf-8").lower()]
    assert problems == []
