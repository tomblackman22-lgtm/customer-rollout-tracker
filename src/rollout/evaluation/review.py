"""Measuring the weekly review (Phase 6).

Two stages, on development seeds, with different seeds so the full run is not the weeks
the trial was read on:

- **trial**: seed 1, 10 weeks spread over the rollout, one model run. Every failed summary
  is read before the full run (measurement rule 1).
- **full**: seed 2, 12 weeks spread over the rollout, three model runs (rule 4).

Each stage also runs the template summary, with no model, as the comparison.

Model replies are appended to `runs/review_<stage>.jsonl` as they arrive, so a run that
stops part-way loses nothing and nothing is paid for twice. Results go to
`results/review_<stage>.json`.
"""

from __future__ import annotations

import datetime as dt
import json
import statistics

from rollout.config import load_config, repo_path
from rollout.costs import spent_gbp, write_costs_doc
from rollout.evaluation.devruns import frozen_params
from rollout.resumable import ResumableRun
from rollout.review.check import check
from rollout.review.figures import week_con, weekly_figures
from rollout.review.render import chart_svg, figure_count, page
from rollout.review.summary import choose, model_summary, template_summary

STAGES = {
    "trial": {"seed": 1, "weeks": 10, "runs": 1},
    "full": {"seed": 2, "weeks": 12, "runs": 3},
}
FIRST_WEEK = dt.date(2025, 3, 3)  # four weeks after the first go-live in any seed
SAMPLE_DIR = "reviews/sample"


class BudgetReached(RuntimeError):
    pass


def last_week_start() -> dt.date:
    g = load_config()["generator"]
    start = g["start_date"]
    start = start if isinstance(start, dt.date) else dt.date.fromisoformat(start)
    end = start + dt.timedelta(days=g["days"] - 1)
    return end - dt.timedelta(days=end.weekday() + 7 * (end.weekday() != 6))


def spread_weeks(n: int) -> list[dt.date]:
    """`n` Mondays evenly spread from FIRST_WEEK to the last complete week."""
    last = last_week_start()
    span = (last - FIRST_WEEK).days // 7
    return [FIRST_WEEK + dt.timedelta(weeks=round(i * span / (n - 1))) for i in range(n)]


def reviews_for(seed: int, weeks: list[dt.date]) -> dict[str, dict]:
    params = frozen_params()
    out = {}
    for week in weeks:
        con = week_con(seed, week + dt.timedelta(days=6), params)
        out[week.isoformat()] = weekly_figures(con, week)
        con.close()
    return out


def _range(values: list) -> dict:
    return {
        "mean": round(statistics.mean(values), 4),
        "min": min(values),
        "max": max(values),
    }


def run_stage(stage: str, llm_call=None) -> dict:
    cfg = load_config()
    spec = STAGES[stage]
    seed = spec["seed"]
    weeks = spread_weeks(spec["weeks"])
    reviews = reviews_for(seed, weeks)

    template = {w: check(template_summary(r), r) for w, r in reviews.items()}
    counts = {w: figure_count(r) for w, r in reviews.items()}

    store = ResumableRun(repo_path(f"runs/review_{stage}.jsonl"))
    cap = cfg["budget"]["cap_gbp"]

    def work(key: str) -> dict:
        if spent_gbp() >= cap:
            raise BudgetReached(f"ledger total has reached the £{cap:.2f} cap")
        week = key.split("/")[-1]
        return model_summary(reviews[week], f"review-{stage}", llm_call=llm_call)

    keys = [f"run{n}/{w}" for n in range(1, spec["runs"] + 1) for w in reviews]
    try:
        store.run(keys, work)
    finally:
        if llm_call is None:
            write_costs_doc()

    # Stored replies are re-checked with the current checker, so a checker fix (rule 2)
    # applies without paying for new replies. The check made at call time is kept as well.
    at_call: dict[str, int] = {}
    for k in keys:
        m = store.results[k]
        at_call[k] = len(m["check"]["unsupported"])
        m["check"] = check(m["text"], reviews[k.split("/")[1]])

    runs = []
    for n in range(1, spec["runs"] + 1):
        items = [(w, store.results[f"run{n}/{w}"]) for w in reviews]
        runs.append(
            {
                "run": n,
                "summaries": len(items),
                "unsupported_numbers_at_call_time": sum(at_call[f"run{n}/{w}"] for w in reviews),
                "numbers_written": sum(m["check"]["numbers"] for _, m in items),
                "unsupported_numbers": sum(len(m["check"]["unsupported"]) for _, m in items),
                "summaries_rejected": sum(choose(reviews[w], m)[1] == "template" for w, m in items),
                "gbp": round(sum(m["usd"] for _, m in items) * cfg["usd_to_gbp"], 6),
                "failures": [
                    {"week": w, "unsupported": m["check"]["unsupported"], "text": m["text"]}
                    for w, m in items
                    if choose(reviews[w], m)[1] == "template"
                ],
            }
        )
    per_review_gbp = [
        m["usd"] * cfg["usd_to_gbp"] for k, m in store.results.items() if k in set(keys)
    ]
    unsupported = [r["unsupported_numbers"] for r in runs]
    h3_max = cfg["hypotheses"]["h3"]["unsupported_numbers_max"]
    out = {
        "stage": stage,
        "seed": seed,
        "weeks": [w.isoformat() for w in weeks],
        "model": cfg["models"]["summary"],
        "detector_run": cfg["detector"]["frozen_run"],
        "figures_per_review": _range([c["figures"] for c in counts.values()]),
        "figures_total": sum(c["figures"] for c in counts.values()),
        "table_figures_unsupported": sum(len(c["unsupported"]) for c in counts.values()),
        "template": {
            "numbers_written": sum(t["numbers"] for t in template.values()),
            "unsupported_numbers": sum(len(t["unsupported"]) for t in template.values()),
        },
        "model_runs": runs,
        "unsupported_per_run": {"min": min(unsupported), "max": max(unsupported)},
        "rejected_per_run": {
            "min": min(r["summaries_rejected"] for r in runs),
            "max": max(r["summaries_rejected"] for r in runs),
        },
        "cost_per_review_gbp": {
            "mean": round(statistics.mean(per_review_gbp), 5),
            "min": round(min(per_review_gbp), 5),
            "max": round(max(per_review_gbp), 5),
        },
        "h3": {
            # Published reviews: a summary with an unsupported number is replaced by the
            # template, so this re-checks what each review would actually show.
            "published_unsupported_numbers": sum(
                len(
                    check(
                        choose(reviews[k.split("/")[1]], store.results[k])[0],
                        reviews[k.split("/")[1]],
                    )["unsupported"]
                )
                for k in keys
            ),
            # The model on its own, before the check.
            "model_alone_held": max(unsupported) <= h3_max,
        },
    }
    path = repo_path(f"results/review_{stage}.json")
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    if stage == "full":
        write_sample(reviews, store.results)
    return out


def write_sample(reviews: dict, results: dict) -> None:
    """The last week of the full run, first model run, as the sample review page."""
    week = sorted(reviews)[-1]
    review = reviews[week]
    summary, source = choose(review, results.get(f"run1/{week}"))
    folder = repo_path(SAMPLE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "README.md").write_text(page(review, summary, source), encoding="utf-8", newline="\n")
    (folder / "chart.svg").write_text(chart_svg(review), encoding="utf-8", newline="\n")
