"""The definition of "stalled" on hand-worked cases (thresholds from config.yaml).

Live rule: 28-day window below 25% of the expected rate, and the next 28 days also low.
Onboarding rule: no milestone for 30 days, and go-live more than 45 days past plan.
"""

from __future__ import annotations

from rollout.generator.label import CENSORED, NOT_STALLED, Label, label_live, label_onboarding

DAYS = 200


def orders(per_day: dict[range, int]) -> list[int]:
    out = [0] * DAYS
    for days, n in per_day.items():
        for d in days:
            out[d] = n
    return out


def test_live_site_that_stops_ordering_stalls_on_the_first_low_day():
    # Expected 7 a week = 1 a day; threshold is 7 orders per 28 days. Orders stop on day 100.
    series = orders({range(0, 100): 1})
    # The window starting day 94 has 6 orders (< 7) and the next 28 days have none.
    assert label_live(series, 0, 7, set(), DAYS) == Label(True, "live", 94)


def test_short_dip_is_not_a_stall():
    series = orders({range(0, DAYS): 1, range(100, 121): 0})  # 21 quiet days
    assert label_live(series, 0, 7, set(), DAYS) == NOT_STALLED


def test_planned_closure_days_are_skipped():
    series = orders({range(0, DAYS): 1, range(100, 140): 0})
    closed = set(range(100, 140))
    assert label_live(series, 0, 7, closed, DAYS) == NOT_STALLED


def test_stop_too_close_to_the_end_is_undecided():
    # Stops on day 170. The first low window starts on day 164 and ends on day 191, leaving
    # 8 days to check for recovery: fewer than half of 28, so the label is undecided.
    series = orders({range(0, 170): 1})
    assert label_live(series, 0, 7, set(), DAYS) == CENSORED


def test_stop_with_half_the_recovery_period_left_still_counts():
    # Stops on day 160: low window from day 154, and 18 quiet days observed after it.
    series = orders({range(0, 160): 1})
    assert label_live(series, 0, 7, set(), DAYS) == Label(True, "live", 154)


def test_onboarding_stall_after_a_long_gap_and_late_go_live():
    # Contract day 0, set-up day 5, then nothing. Plan date day 35, so late from day 81.
    assert label_onboarding([0, 5], None, 35, DAYS) == Label(True, "onboarding", 6)


def test_slow_but_finished_onboarding_is_not_a_stall():
    # Gaps of 25 days at most and go-live on day 75, within plan + 45 = day 80.
    assert label_onboarding([0, 25, 50], 75, 35, DAYS) is None


def test_long_gap_but_on_time_go_live_is_not_a_stall():
    assert label_onboarding([0, 5], 40, 35, DAYS) is None


def test_onboarding_still_waiting_at_the_end_is_undecided():
    # Steady progress every 20 days; the last milestone on day 180 leaves a 19-day wait at
    # the end of the data, past half the 30-day gap, so it could still become a stall.
    assert label_onboarding(list(range(0, 181, 20)), None, 35, DAYS) == CENSORED


def test_onboarding_with_a_short_wait_at_the_end_is_not_a_stall():
    assert label_onboarding(list(range(0, 191, 10)), None, 35, DAYS) == NOT_STALLED


def test_long_gap_before_the_plan_date_is_missed_is_undecided():
    # No milestone for 170 days, but the plan date (day 170) plus 45 is after the data ends.
    assert label_onboarding([0, 10], None, 170, DAYS) == CENSORED
