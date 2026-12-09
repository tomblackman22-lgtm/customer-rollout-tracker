"""Write the dashboard into `docs/`, and check every number on it against its source.

`write_site()` writes the pages. `verify(pages)` returns a list of problems, empty when:

- every `data-src` value equals its source value, formatted as its `data-fmt` says;
- no digit appears anywhere else in a page's text (so no number escaped the tags), apart
  from the hypothesis names H1 to H3 and the summary block;
- the summary block passes the same number check as the weekly review;
- nothing is loaded from the network and there is no script, so the pages open from the
  file system with the network off.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from rollout.config import repo_path
from rollout.dashboard.pages import FILES, S, build
from rollout.dashboard.render import Src, fmt
from rollout.review.check import check

OUT_DIR = "docs"
ALLOWED_DIGITS = re.compile(r"\bH[1-3]\b")


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, str, str]] = []  # (source, format, text shown)
        self.loose: list[str] = []  # text outside tags and the summary
        self.summary: list[str] = []
        self.problems: list[str] = []
        self._tag: tuple[str, str, str] | None = None  # (element, source, format)
        self._buf = ""
        self._summary_depth = 0
        self._skip = 0  # inside <style> or <title>-free zones we do not read

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script":
            self.problems.append("has a <script> element")
        for name in ("src", "href"):
            url = a.get(name) or ""
            if tag != "a" and re.match(r"(?i)(https?:)?//", url):
                self.problems.append(f"<{tag}> loads {url} from the network")
        if self._summary_depth:
            if tag == "div":
                self._summary_depth += 1
            return
        if tag == "div" and "data-checked" in a:
            self._summary_depth = 1
            return
        if "data-src" in a:
            self._tag, self._buf = (tag, a["data-src"], a.get("data-fmt", "n")), ""

    def handle_endtag(self, tag):
        if self._summary_depth:
            if tag == "div":
                self._summary_depth -= 1
            return
        if self._tag and tag == self._tag[0]:
            self.tags.append((self._tag[1], self._tag[2], self._buf))
            self._tag = None

    def handle_data(self, data):
        if self._summary_depth:
            self.summary.append(data)
        elif self._tag:
            self._buf += data
        else:
            self.loose.append(data)


def verify(pages: dict[str, str]) -> list[str]:
    src = Src(FILES)
    problems: list[str] = []
    for name, text in pages.items():
        if not name.endswith(".html"):
            continue
        r = _Reader()
        r.feed(text)
        problems += [f"{name}: {p}" for p in r.problems]
        if not r.tags:
            problems.append(f"{name}: no traced values at all")
        for where, kind, shown in r.tags:
            file, key = where.split("#", 1)
            try:
                expected = fmt(src.get(file, key), kind)
            except (KeyError, IndexError, ValueError, TypeError) as e:
                problems.append(f"{name}: cannot resolve {where}: {e!r}")
                continue
            if shown != expected:
                problems.append(f"{name}: shows {shown!r} but {where} gives {expected!r}")
        loose = ALLOWED_DIGITS.sub("", " ".join(r.loose))
        for m in re.finditer(r"\S*\d\S*", loose):
            problems.append(f"{name}: untraced number {m.group()!r}")
        if r.summary:
            result = check(" ".join(r.summary), src.get(S, "review"))
            if not result["passed"]:
                problems.append(f"{name}: summary has unsupported {result['unsupported']}")
        if "Sample data." not in text:
            problems.append(f"{name}: no sample-data notice")
    return problems


def write_site() -> dict[str, str]:
    pages = build()
    folder = repo_path(OUT_DIR)
    for name, text in pages.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return pages
