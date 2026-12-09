"""The number checker: every number in a piece of text must match a computed figure.

It sees exactly what the summary writer saw (the review dict from `figures.py`), and
accepts a number only if that dict holds it. A summary with any unsupported number is
rejected.

What counts as a number in the text:

- dates, as `2026-06-22`, `22 June 2026`, `22 June` or `June 22`: must be a date in the data;
- site and owner codes such as `S0162` or `O3`: must be in the data;
- digits, with or without `%` or "per cent": must equal a value in the data. A value may be
  written rounded (88.4 as "88") and a change may be written without its sign ("fell by
  77" for -77). A percentage must match a percentage in the data;
- number words ("three", "twelve", "half", "twice", "a dozen"): checked the same way.

Ordinals ("first", "second") are not counted: "first order" is the name of a metric.
"""

from __future__ import annotations

import datetime as dt
import re

MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        start=1,
    )
}
WORDS = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}
WORDS |= {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80}
WORDS |= {"ninety": 90, "hundred": 100, "dozen": 12, "half": 0.5, "twice": 2, "double": 2}
WORDS |= {"doubled": 2, "triple": 3, "tripled": 3, "quarter": 0.25, "third": None}
# "third" is an ordinal as often as a fraction; it is left out (None) like other ordinals.

_MONTH = "(" + "|".join(MONTHS) + ")"
DATE_PATTERNS = (
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), ("y", "m", "d")),
    # The first day of a range, "16 to 22 March": the month comes from the second day.
    # (Added after the trial, where the checker wrongly rejected "16" as a bare number.)
    (
        re.compile(
            rf"\b(\d{{1,2}})(?:st|nd|rd|th)?"
            rf"(?=\s?(?:to|–|-|and)\s?\d{{1,2}}(?:st|nd|rd|th)? {_MONTH}\b)",
            re.I,
        ),
        ("d", "M"),
    ),
    (
        re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {_MONTH}(?: (\d{{4}}))?\b", re.I),
        ("d", "M", "y"),
    ),
    (
        re.compile(rf"\b{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?(?:,? (\d{{4}}))?\b", re.I),
        ("M", "d", "y"),
    ),
)
CODE = re.compile(r"\b[SO]\d{1,4}\b")
NUMBER = re.compile(r"(?<![\w.])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s?%|\s?per ?cent)?", re.I)
WORD = re.compile(r"\b(" + "|".join(WORDS) + r")\b", re.I)
RULE_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _walk(value, key=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v, key)
    else:
        yield key, value
    # Numbers in a field's name ("retention_week_4_pct") are part of what the writer saw.
    for k in value if isinstance(value, dict) else ():
        for n in re.findall(r"_(\d+)(?=_|$)", k):
            yield "", int(n)


def allowed(review: dict, extra_numbers: tuple = ()) -> dict:
    """The numbers, percentages, dates and codes the text may use."""
    numbers: set[float] = set(extra_numbers)
    pcts: set[float] = set()
    dates: set[dt.date] = set()
    codes: set[str] = set()
    for key, value in _walk(review):
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, int | float):
            numbers.add(abs(float(value)))
            if key.endswith("_pct"):
                pcts.add(abs(float(value)))
        elif isinstance(value, str):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                dates.add(dt.date.fromisoformat(value))
            elif CODE.fullmatch(value):
                codes.add(value)
            else:
                # Numbers inside reason text, such as "below 50% ... over 28 days".
                for n in RULE_NUMBER.findall(value):
                    numbers.add(float(n))
                    pcts.add(float(n))
    for d in dates:
        numbers.add(float(d.year))
    return {"numbers": numbers, "pcts": pcts, "dates": dates, "codes": codes}


def _matches(value: float, written: str, pool: set[float]) -> bool:
    decimals = len(written.split(".")[1]) if "." in written else 0
    return any(round(p, decimals) == value for p in pool)


def _date_ok(parts: dict, dates: set[dt.date]) -> bool:
    return any(
        d.month == parts["m"] and d.day == parts["d"] and parts.get("y") in (None, d.year)
        for d in dates
    )


def check(text: str, review: dict, extra_numbers: tuple = ()) -> dict:
    """Every number found in `text`, and the ones the review does not support."""
    ok = allowed(review, extra_numbers)
    found: list[str] = []
    unsupported: list[str] = []
    spans: list[tuple[int, int]] = []

    def taken(m) -> bool:
        return any(a < m.end() and m.start() < b for a, b in spans)

    for pattern, order in DATE_PATTERNS:
        for m in pattern.finditer(text):
            if taken(m):
                continue
            parts = {}
            for name, raw in zip(order, m.groups(), strict=True):
                if raw is None:
                    continue
                if name == "M":
                    parts["m"] = MONTHS[raw.lower()]
                else:
                    parts[name] = int(raw)
            spans.append(m.span())
            found.append(m.group())
            if not _date_ok(parts, ok["dates"]):
                unsupported.append(m.group())
    for m in CODE.finditer(text):
        spans.append(m.span())
        found.append(m.group())
        if m.group() not in ok["codes"]:
            unsupported.append(m.group())
    for m in NUMBER.finditer(text):
        if taken(m):
            continue
        raw = m.group()
        is_pct = "%" in raw or "cent" in raw.lower()
        digits = re.sub(r"(?i)\s?(%|per ?cent)$", "", raw).replace(",", "").lstrip("-")
        found.append(raw)
        pool = ok["pcts"] if is_pct else ok["numbers"]
        if not _matches(float(digits), digits, pool):
            unsupported.append(raw)
    for m in WORD.finditer(text):
        value = WORDS[m.group().lower()]
        if value is None:
            continue
        found.append(m.group())
        if not _matches(float(value), str(value), ok["numbers"]):
            unsupported.append(m.group())
    return {"numbers": len(found), "unsupported": unsupported, "passed": not unsupported}
