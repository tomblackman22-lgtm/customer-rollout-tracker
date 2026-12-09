"""The blind-marking page must not carry anything that gives the answers away."""

import re

from rollout.config import repo_path


def test_template_has_a_pack_slot_and_no_network():
    page = repo_path("tools/mark.html").read_text(encoding="utf-8")
    assert "/*PACK*/null" in page
    assert not re.search(r"(src|href)=\"https?://", page)


def test_built_packs_hide_sites_and_scenarios():
    for name in ("trial", "main"):
        path = repo_path(f"heldout/marking/{name}.html")
        if not path.exists():
            continue
        page = path.read_text(encoding="utf-8")
        assert not re.search(r"S\d{4}", page)
        for word in ("ho_", "scenario", "stall_date", "stalls", "truth"):
            assert word not in page
