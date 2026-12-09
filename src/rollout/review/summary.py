"""The written summary at the top of the weekly review: a template, or a model.

The template fills fixed sentences from the figures. The model is given the same figures
and asked for a short summary; `check.py` then rejects it if any number is unsupported,
and the review falls back to the template.
"""

from __future__ import annotations

import datetime as dt
import json

from rollout.review.check import check

SYSTEM = """You write the short summary at the top of a weekly review for a team rolling out
a software product to many customer sites. Owners are the team members responsible for
groups of sites. A flagged site is one the early-warning rules think may be stalling.

Write 4 to 6 sentences, under 130 words, as one plain paragraph: no headings, no bullet
points, no markdown. Use British English and a calm, factual tone.

Cover what changed this week, where the risk is (which owners have flagged sites, and how
many sites were newly flagged), and onboarding sites past their planned go-live date.

Rules for numbers, which are checked automatically:
- Every number you write must appear in the data exactly as given. Percentages are given
  as whole numbers in fields ending _pct; write them with a % sign.
- Do not calculate anything: no totals, differences, ratios, averages or rounding of your
  own. If a figure you want is not in the data, describe it without a number.
- Write numbers as digits, not words.
- Write dates as they are given, or as day and month (for example 22 June).
- Do not mention data fields that are null."""


def _day(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B')}"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def template_summary(review: dict) -> str:
    """Fixed sentences filled from the figures. Every number is a figure, unchanged."""
    f = review["figures"]
    parts = [
        f"In the week of {_day(f['week_start'])} to {_day(f['week_end'])}, "
        f"{f['weekly_active_sites']} of {f['sites_live_in_week']} live sites were weekly active"
        + (f" ({f['weekly_active_pct']}%)" if f["weekly_active_pct"] is not None else "")
        + f", against {f['weekly_active_sites_last_week']} the week before."
    ]
    if f["orders_change_pct"] is not None:
        direction = "up" if f["orders_change"] >= 0 else "down"
        parts.append(
            f"Sites placed {f['orders_this_week']} orders, {direction} "
            f"{abs(f['orders_change_pct'])}% on last week's {f['orders_last_week']}."
        )
    else:
        parts.append(f"Sites placed {f['orders_this_week']} orders.")
    owners = [o for o in review["owners"] if o["flagged"]]
    worst = max(owners, key=lambda o: (o["flagged"], o["owner"]), default=None)
    flag_text = (
        f"{_plural(f['sites_flagged'], 'site is', 'sites are')} flagged, "
        f"{f['sites_newly_flagged_this_week']} of them newly this week"
    )
    if worst:
        flag_text += f"; {worst['owner']} has the most, with {worst['flagged']}"
    parts.append(flag_text + ".")
    late, onboarding = f["sites_onboarding_past_planned_go_live"], f["sites_onboarding"]
    share = f"all {onboarding}" if late == onboarding else f"{late} of the {onboarding}"
    parts.append(
        f"{_plural(f['sites_went_live_this_week'], 'site', 'sites')} went live this week"
        + (f", and {share} still onboarding are past their planned go-live." if onboarding else ".")
    )
    return " ".join(parts)


def prompt(review: dict) -> str:
    return "Here is this week's data as JSON. Write the summary.\n\n" + json.dumps(
        review, indent=1, default=str
    )


def model_summary(review: dict, run: str, llm_call=None) -> dict:
    """Ask the model for a summary and check it. Returns the text, the check and the cost."""
    if llm_call is None:
        from rollout.llm import call as llm_call
    reply = llm_call(run, system=SYSTEM, user=prompt(review), effort="low", max_tokens=2000)
    text = " ".join(reply.text.split())
    result = check(text, review)
    return {
        "text": text,
        "stop_reason": reply.stop_reason,
        "served_by": reply.served_by,
        "usd": round(reply.usage.usd, 6),
        "input_tokens": reply.usage.input_tokens,
        "output_tokens": reply.usage.output_tokens,
        "check": result,
    }


def choose(review: dict, model: dict | None) -> tuple[str, str]:
    """The summary the review shows: the model's if it passed the check, else the template."""
    if model and model["check"]["passed"] and model["stop_reason"] == "end_turn":
        return model["text"], "model"
    return template_summary(review), "template"
