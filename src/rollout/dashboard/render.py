"""Building blocks for the dashboard pages: traced values, tables, the page frame and styles.

Every value a page shows from a results file goes through `Src.v`, which writes it inside a
`data-src` tag naming the file and key it came from and how it was formatted:

    <span data-src="results/heldout_evaluation.json#across_seeds.detector_recall.mean"
          data-fmt="pct">61%</span>

The build test (tests/test_dashboard.py) looks every tag up again, checks the text equals
the formatted source value, and checks no other digit appears in any page outside a tag.
"""

from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path

from rollout.config import repo_path

REPO_URL = "https://github.com/tomblackman22-lgtm/customer-rollout-tracker"

PAGES = (
    ("index.html", "Overview"),
    ("sites.html", "Sites"),
    ("at-risk.html", "At risk"),
    ("actions.html", "Action list"),
    ("review.html", "Weekly review"),
    ("results.html", "Results"),
)

NOTICE = (
    "Sample data. Every group, site, owner and number on this dashboard is synthetic, "
    "made by the project's data generator. None of it describes a real business."
)


def lookup(data, key: str):
    for part in key.split("."):
        data = data[int(part)] if isinstance(data, list) else data[part]
    return data


def fmt(value, kind: str) -> str:
    """The text shown for a source value. `kind` is stored with it so it can be re-checked."""
    if value is None:
        return "n/a"
    if kind == "n":
        return f"{value}"
    if kind == "pct":  # a share, 0.61 -> 61%
        return f"{round(value * 100)}%"
    if kind == "pctn":  # already a whole percentage, 61 -> 61%
        return f"{value}%"
    if kind == "pct1":  # a share to one decimal, 0.995 -> 99.5%
        return f"{value * 100:.1f}%"
    if kind == "d1":
        return f"{value:.1f}"
    if kind == "abs1":  # a size to one decimal, -6.7 -> 6.7
        return f"{abs(value):.1f}"
    if kind == "gbp3":
        return f"£{value:.3f}"
    if kind == "date":
        d = dt.date.fromisoformat(value)
        return f"{d.day} {d.strftime('%B %Y')}"
    if kind == "yesno":
        return "Yes" if value else "No"
    if kind == "met":
        return "Met" if value else "Not met"
    if kind == "held":
        return "Held" if value else "Not held"
    if kind == "len":  # how many items a list holds
        return f"{len(value)}"
    if kind == "text":
        return f"{value}"
    raise ValueError(f"unknown format {kind!r}")


def esc(text: str) -> str:
    return html.escape(text, quote=True)


class Src:
    """The results files the pages draw on, and the traced-value helper."""

    def __init__(self, files: tuple[str, ...]):
        self.files = {
            f: json.loads(repo_path(f).read_text(encoding="utf-8"))
            if f.endswith(".json")
            else _yaml(f)
            for f in files
        }

    def get(self, file: str, key: str):
        return lookup(self.files[file], key)

    def v(self, file: str, key: str, kind: str = "n", tag: str = "span") -> str:
        text = fmt(self.get(file, key), kind)
        return f'<{tag} data-src="{file}#{key}" data-fmt="{kind}">{esc(text)}</{tag}>'


def _yaml(path: str):
    import yaml

    return yaml.safe_load(repo_path(path).read_text(encoding="utf-8"))


def table(headers: list[str], rows: list[list[str]], caption: str, numeric: set[int]) -> str:
    """A table inside a scroll box, so wide tables scroll sideways on a phone."""
    head = "".join(
        f'<th scope="col"{" class=num" if i in numeric else ""}>{h}</th>'
        for i, h in enumerate(headers)
    )
    body = "\n".join(
        "<tr>"
        + "".join(
            (
                f"<th scope=row>{c}</th>"
                if i == 0
                else f"<td{' class=num' if i in numeric else ''}>{c}</td>"
            )
            for i, c in enumerate(r)
        )
        + "</tr>"
        for r in rows
    )
    return (
        f'<div class="scroll" tabindex="0" role="region" aria-label="{esc(caption)}">'
        f"<table><caption>{caption}</caption><thead><tr>{head}</tr></thead>"
        f"<tbody>\n{body}\n</tbody></table></div>"
    )


def page(name: str, title: str, body: str, sample_line: str) -> str:
    nav = "".join(
        f'<li><a href="{f}"{" aria-current=page" if f == name else ""}>{t}</a></li>'
        for f, t in PAGES
    )
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}: Customer Rollout Tracker (sample data)</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header>
<p class="brand">Customer Rollout Tracker</p>
<nav aria-label="Pages"><ul>{nav}</ul></nav>
</header>
<p class="notice" role="note"><strong>Sample data.</strong> {esc(NOTICE.split(". ", 1)[1])}</p>
<main id="main">
<h1>{esc(title)}</h1>
<p class="when">{sample_line}</p>
{body}
</main>
<footer>
<p>Built from the results files in the
<a href="{REPO_URL}">project repository</a> by <code>rollout dashboard</code>.
Every figure carries a tag naming the file and field it came from.</p>
</footer>
</body>
</html>
"""


# The stylesheet is a plain file beside this module, copied into docs/ as it is.
STYLE = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
