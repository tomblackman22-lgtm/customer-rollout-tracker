"""Where ground truth lives. Only the generator (which writes it) and the evaluation (which
reads it) may import this module. A test enforces that no tracker module does.
"""

from __future__ import annotations

import json
from pathlib import Path

from rollout.config import load_config, repo_path


def truth_path(seed: int, root: Path | None = None) -> Path:
    base = root if root is not None else repo_path(load_config()["paths_data"]["truth"])
    return base / f"seed_{seed}" / "truth.json"


def write_truth(seed: int, truth: dict, root: Path | None = None) -> Path:
    path = truth_path(seed, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(truth, indent=1, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def read_truth(seed: int, root: Path | None = None) -> dict:
    return json.loads(truth_path(seed, root).read_text(encoding="utf-8"))
