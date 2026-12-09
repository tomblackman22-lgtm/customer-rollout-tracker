"""The definition of "stalled" (docs/DATA.md), applied to a site's clean event stream.

Labels come from the definition, not from the scenario the generator intended, so a site
that stalls by chance is labelled stalled and a planned stall that never meets the
definition is not. Thresholds are in config.yaml under stall_definition.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate

from rollout.config import load_config


@dataclass(frozen=True)
class Label:
    stalls: bool | None  # None: the data ends before the definition can be decided
    kind: str | None  # "onboarding" or "live"
    stall_day: int | None  # day index of the stall date


NOT_STALLED = Label(False, None, None)
CENSORED = Label(None, None, None)


def label_onboarding(milestone_days: list[int], go_live: int | None, planned: int, days: int):
    """milestone_days: days on which a milestone before go-live was reached, contract included."""
    rule = load_config()["stall_definition"]["onboarding"]
    gap, late_by = rule["no_progress_days"], rule["late_go_live_days"]
    reached = sorted(set(milestone_days))
    for i, last in enumerate(reached):
        nxt = reached[i + 1] if i + 1 < len(reached) else go_live
        if nxt is not None and nxt <= last + gap:
            continue
        if nxt is None and days - 1 < last + gap:
            # Still waiting at the end of the data: undecided if the wait is already long.
            return CENSORED if days - 1 - last >= gap // 2 else NOT_STALLED
        late = go_live > planned + late_by if go_live is not None else days - 1 > planned + late_by
        if late:
            return Label(True, "onboarding", last + 1)
        if go_live is None:
            return CENSORED  # no progress for the gap, but the plan date is not yet missed
    return None  # no onboarding stall; the caller goes on to check after go-live


def label_live(
    orders_by_day: list[int], go_live: int, expected_weekly: float, closed: set[int], days: int
) -> Label:
    rule = load_config()["stall_definition"]["live"]
    window, share, recovery = rule["window_days"], rule["low_share"], rule["recovery_days"]
    threshold = share * expected_weekly * window / 7
    prefix = [0, *accumulate(orders_by_day)]

    def total(a: int, b: int) -> int:
        return prefix[b] - prefix[a]

    for d in range(go_live, days - window + 1):
        if any(c in closed for c in range(d, d + window)):
            continue
        if total(d, d + window) >= threshold:
            continue
        remaining = min(recovery, days - (d + window))
        if remaining < recovery // 2:
            return CENSORED
        if total(d + window, d + window + remaining) < threshold * remaining / recovery:
            return Label(True, "live", d)
    return NOT_STALLED


def label_site(
    milestone_days: list[int],
    go_live: int | None,
    planned: int,
    orders_by_day: list[int],
    expected_weekly: float,
    closed: set[int],
    days: int,
) -> Label:
    onboarding = label_onboarding(milestone_days, go_live, planned, days)
    if onboarding is not None:
        return onboarding
    if go_live is None:
        return NOT_STALLED
    return label_live(orders_by_day, go_live, expected_weekly, closed, days)
