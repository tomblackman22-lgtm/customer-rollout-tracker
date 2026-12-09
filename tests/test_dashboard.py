"""The dashboard build test: every number on every page matches the results files.

The pages are built from committed files only (results/*.json and config.yaml), so these
tests need no generated data. `make reproduce` checks that results/dashboard.json itself
rebuilds from the seed.
"""

from __future__ import annotations

import re

import pytest

from rollout.config import repo_path
from rollout.dashboard.build import verify
from rollout.dashboard.pages import build
from rollout.dashboard.render import PAGES, fmt


@pytest.fixture(scope="module")
def pages() -> dict[str, str]:
    return build()


def test_every_number_on_every_page_matches_its_source(pages):
    assert verify(pages) == []


def test_committed_pages_are_a_fresh_build(pages):
    for name, text in pages.items():
        on_disk = repo_path(f"docs/{name}").read_bytes().decode("utf-8")
        assert on_disk == text, f"docs/{name} is stale; run `rollout dashboard`"


def test_every_page_links_every_page_and_says_sample_data(pages):
    for name, _ in PAGES:
        text = pages[name]
        assert "Sample data." in text
        for other, _ in PAGES:
            assert f'href="{other}"' in text
        assert '<meta name="viewport"' in text


def test_pages_hold_many_traced_values(pages):
    counts = {n: t.count("data-src=") for n, t in pages.items() if n.endswith(".html")}
    assert min(counts.values()) >= 10
    assert counts["sites.html"] > 1000  # every site row is traced


def test_status_is_never_colour_alone(pages):
    # At-risk sites say so in words, and the chart's lines are told apart by dash and label.
    assert ">At risk</span>" in pages["sites.html"]
    assert "stroke-dasharray" in pages["index.html"]
    assert "Live (solid)" in pages["index.html"] and "Active (dashed)" in pages["index.html"]


# The check itself catches each kind of error.


def test_check_catches_an_untraced_number(pages):
    bad = pages["index.html"].replace("sites live, of", "sites live (7 new), of", 1)
    assert any("untraced number" in p for p in verify({"index.html": bad}))


def test_check_catches_a_wrong_value(pages):
    bad = re.sub(r'(data-fmt="pct">)(\d+)%', r"\g<1>999%", pages["results.html"], count=1)
    assert any("shows '999%'" in p for p in verify({"results.html": bad}))


def test_check_catches_a_wrong_number_in_the_summary(pages):
    m = re.search(r'data-checked="review">\s*<p>(.*?)</p>', pages["review.html"], re.S)
    number = re.search(r"\b\d{3,}\b", m.group(1)).group()
    bad = pages["review.html"].replace(m.group(1), m.group(1).replace(number, "98765", 1), 1)
    assert any("summary has unsupported" in p for p in verify({"review.html": bad}))


def test_check_catches_network_loads_and_scripts(pages):
    bad = pages["index.html"].replace(
        '<link rel="stylesheet" href="style.css">',
        '<link rel="stylesheet" href="https://example.com/a.css"><script>1</script>',
    )
    problems = verify({"index.html": bad})
    assert any("from the network" in p for p in problems)
    assert any("<script>" in p for p in problems)


def test_check_catches_a_missing_notice(pages):
    bad = pages["actions.html"].replace("Sample data.", "Data.")
    assert any("sample-data notice" in p for p in verify({"actions.html": bad}))


@pytest.mark.parametrize(
    ("value", "kind", "shown"),
    [
        (0.6077, "pct", "61%"),
        (0.9946, "pct1", "99.5%"),
        (95, "pctn", "95%"),
        (-6.7, "abs1", "6.7"),
        (0.01534, "gbp3", "£0.015"),
        ("2026-07-05", "date", "5 July 2026"),
        (False, "met", "Not met"),
        ([1, 2, 3], "len", "3"),
        (None, "n", "n/a"),
    ],
)
def test_formats(value, kind, shown):
    assert fmt(value, kind) == shown
