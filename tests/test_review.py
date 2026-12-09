"""The weekly review: hand-worked figures, the number checker, the template and the fallback."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import duckdb
import pytest

from rollout.review.check import check
from rollout.review.figures import weekly_figures
from rollout.review.render import chart_svg, figure_count, page
from rollout.review.summary import choose, model_summary, template_summary

MON = dt.date(2025, 3, 10)
SUN = MON + dt.timedelta(days=6)


@pytest.fixture()
def con():
    """Three sites, two owners, worked by hand.

    S1 (Asha): live since February, active both weeks, 10 orders then 12.
    S2 (Asha): live since February, active last week only, 5 orders then 1; flagged since
               Wednesday this week.
    S3 (Ben):  contracted, not live, planned go-live 1 March (past plan); flagged since
               last Sunday and still flagged.
    """
    c = duckdb.connect()
    c.execute(
        "CREATE TABLE raw_owners AS SELECT * FROM "
        "(VALUES ('O1','Asha'),('O2','Ben')) t(owner_id, name)"
    )
    c.execute(
        "CREATE TABLE stg_sites AS SELECT * FROM (VALUES "
        "('S1','O1',10),('S2','O1',6),('S3','O2',4)) t(site_id, owner_id, expected_weekly_orders)"
    )
    c.execute(
        "CREATE TABLE site_status AS SELECT site_id, owner_id, CAST(c AS DATE) contract_signed, "
        "CAST(g AS DATE) go_live, CAST(p AS DATE) planned_go_live FROM (VALUES "
        "('S1','O1','2025-01-06','2025-02-03','2025-02-03'),"
        "('S2','O1','2025-01-06','2025-02-10','2025-02-10'),"
        "('S3','O2','2025-01-20',NULL,'2025-03-01')) t(site_id, owner_id, c, g, p)"
    )
    c.execute(
        "CREATE TABLE site_metrics AS SELECT site_id, owner_id, go_live IS NOT NULL AS is_live, "
        "CASE site_id WHEN 'S1' THEN 3 WHEN 'S2' THEN 6 END AS days_to_first_order "
        "FROM site_status"
    )
    c.execute(
        "CREATE TABLE site_weeks AS SELECT site_id, CAST(w AS DATE) week_start, orders, users, "
        "weekly_active FROM (VALUES "
        "('S1','2025-03-03',10,3,TRUE),('S1','2025-03-10',12,3,TRUE),"
        "('S2','2025-03-03',5,2,TRUE),('S2','2025-03-10',1,1,FALSE)) "
        "t(site_id, w, orders, users, weekly_active)"
    )
    c.execute(
        "CREATE TABLE retention AS SELECT * FROM (VALUES (4,2,2),(8,1,1),(12,0,0)) "
        "t(week_n, sites_eligible, sites_retained)"
    )
    c.execute(
        "CREATE TABLE owner_actions AS SELECT owner_id, owner_name, CAST(d AS DATE) AS day, "
        "site_id, expected_weekly_orders, new_flag, CAST(s AS DATE) flagged_since, "
        "[reason] AS reasons FROM (VALUES "
        "('O2','Ben','2025-03-09','S3',4,TRUE,'2025-03-09','No onboarding progress for 28+ days'),"
        "('O2','Ben','2025-03-16','S3',4,FALSE,'2025-03-09','No onboarding progress for 28+ days'),"
        "('O1','Asha','2025-03-16','S2',6,FALSE,'2025-03-12','No orders for 7 days')) "
        "t(owner_id, owner_name, d, site_id, expected_weekly_orders, new_flag, s, reason)"
    )
    return c


@pytest.fixture()
def review(con):
    return weekly_figures(con, MON)


def test_headline_figures_match_the_hand_worked_week(review):
    f = review["figures"]
    assert (f["week_start"], f["week_end"]) == ("2025-03-10", "2025-03-16")
    assert f["sites_contracted"] == 3
    assert f["sites_live"] == 2
    assert f["sites_went_live_this_week"] == 0
    assert (f["sites_onboarding"], f["sites_onboarding_past_planned_go_live"]) == (1, 1)
    assert (f["weekly_active_sites"], f["sites_live_in_week"], f["weekly_active_pct"]) == (1, 2, 50)
    assert (f["weekly_active_sites_last_week"], f["weekly_active_change"]) == (2, -1)
    assert (f["orders_this_week"], f["orders_last_week"]) == (13, 15)
    assert (f["orders_change"], f["orders_change_pct"]) == (-2, -13)
    assert f["orders_vs_expected_pct"] == 81  # 13 of 16 expected
    assert (f["sites_flagged"], f["sites_flagged_last_week"]) == (2, 1)
    assert (f["sites_newly_flagged_this_week"], f["sites_no_longer_flagged"]) == (1, 0)
    assert f["median_days_to_first_order"] == 4  # median of 3 and 6, rounded half to even
    assert (f["retention_week_4_pct"], f["retention_week_12_pct"]) == (100, None)


def test_owner_rows_and_flagged_list(review):
    assert review["owners"] == [
        {"owner": "Asha", "sites_live": 2, "weekly_active": 1, "flagged": 1, "newly_flagged": 1},
        {"owner": "Ben", "sites_live": 0, "weekly_active": 0, "flagged": 1, "newly_flagged": 0},
    ]
    assert [(s["site"], s["new_this_week"]) for s in review["flagged"]] == [
        ("S2", True),
        ("S3", False),
    ]


def test_checker_passes_numbers_written_as_given_or_rounded(review):
    text = (
        "In the week of 10 to 16 March 2025 (2025-03-16), 1 of 2 live sites was active "
        "(50%). Orders fell by 2, or 13 per cent, to 13. S2 was flagged on March 12; Asha "
        "and Ben each have one flagged site. Retention at week 4 was 100%."
    )
    result = check(text, review)
    assert result["unsupported"] == []
    assert result["numbers"] >= 12


@pytest.mark.parametrize(
    "bad",
    [
        "Orders were 14.",  # not a figure
        "Activity was 51%.",  # wrong percentage
        "Orders fell 2%.",  # 2 is a figure, but not a percentage
        "S9 was flagged.",  # unknown site
        "It was flagged on 11 March.",  # date not in the data
        "From 11 to 16 March.",  # first day of a range not in the data
        "Nine sites are flagged.",  # number word not in the data
        "Half the sites were active.",  # a derived share
    ],
)
def test_checker_rejects_numbers_the_data_does_not_hold(review, bad):
    assert not check(bad, review)["passed"]


def test_template_summary_passes_the_checker(review):
    text = template_summary(review)
    assert check(text, review)["passed"]
    assert "Asha has the most" in text or "Ben has the most" in text


def test_tables_hold_only_computed_figures(review):
    counted = figure_count(review)
    assert counted["unsupported"] == []
    assert counted["figures"] > 40


def _fake_call(text, stop="end_turn"):
    usage = SimpleNamespace(usd=0.01, input_tokens=100, output_tokens=50)

    def call(run, **_):
        return SimpleNamespace(text=text, stop_reason=stop, served_by="fake", usage=usage)

    return call


def test_a_summary_with_an_unsupported_number_falls_back_to_the_template(review):
    good = model_summary(review, "t", llm_call=_fake_call("Orders were 13, down from 15."))
    assert choose(review, good) == ("Orders were 13, down from 15.", "model")
    bad = model_summary(review, "t", llm_call=_fake_call("Orders were 14, down from 15."))
    assert bad["check"]["unsupported"] == ["14"]
    assert choose(review, bad) == (template_summary(review), "template")
    cut = model_summary(review, "t", llm_call=_fake_call("Orders were 13", stop="max_tokens"))
    assert choose(review, cut)[1] == "template"


def test_page_and_chart_carry_the_sample_notice_and_text_labels(review):
    text = page(review, template_summary(review), "template")
    assert "Sample data" in text and "filled from a template" in text
    svg = chart_svg(review)
    assert "(solid)" in svg and "(dashed)" in svg  # lines told apart without colour


def test_known_limit_a_wrong_number_that_equals_another_figure_passes(review):
    # Two sites are flagged, but 3 is also a figure (sites contracted), so the checker
    # cannot tell. Reading the trial summaries by hand is how this is caught.
    assert check("3 sites are flagged.", review)["passed"]
