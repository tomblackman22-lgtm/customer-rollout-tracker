"""The weekly review as a Markdown page and an SVG chart, every number from `figures.py`."""

from __future__ import annotations

import datetime as dt

from rollout.review.check import check

HEADLINE = (
    ("Sites contracted", "sites_contracted", None),
    ("Sites live", "sites_live", None),
    ("Went live this week", "sites_went_live_this_week", None),
    ("Still onboarding", "sites_onboarding", None),
    ("Onboarding and past planned go-live", "sites_onboarding_past_planned_go_live", None),
    ("Weekly active sites", "weekly_active_sites", "weekly_active_sites_last_week"),
    ("Weekly active, % of live sites", "weekly_active_pct", None),
    ("Orders", "orders_this_week", "orders_last_week"),
    ("Orders, % of expected", "orders_vs_expected_pct", None),
    ("Sites flagged", "sites_flagged", "sites_flagged_last_week"),
    ("Newly flagged this week", "sites_newly_flagged_this_week", None),
    ("No longer flagged", "sites_no_longer_flagged", None),
    ("Retention at week 4, %", "retention_week_4_pct", None),
    ("Retention at week 8, %", "retention_week_8_pct", None),
    ("Retention at week 12, %", "retention_week_12_pct", None),
    ("Median days to first order", "median_days_to_first_order", None),
)


def _v(x) -> str:
    return "n/a" if x is None else f"{x}"


def _day(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def tables(review: dict) -> str:
    f = review["figures"]
    out = ["## Headline figures", "", "| Figure | This week | Last week |", "|---|---:|---:|"]
    for label, key, last in HEADLINE:
        out.append(f"| {label} | {_v(f[key])} | {_v(f[last]) if last else ''} |")
    out += [
        "",
        "## Owners",
        "",
        "| Owner | Sites live | Weekly active | Flagged | Newly flagged |",
        "|---|---:|---:|---:|---:|",
    ]
    for o in review["owners"]:
        out.append(
            f"| {o['owner']} | {o['sites_live']} | {o['weekly_active']} | {o['flagged']} "
            f"| {o['newly_flagged']} |"
        )
    out += ["", "## Flagged sites", ""]
    if review["flagged"]:
        out += [
            "Newly flagged sites first, then by expected weekly orders.",
            "",
            "| Site | Owner | Flagged since | New | Expected weekly orders | Main reason |",
            "|---|---|---|---|---:|---|",
        ]
        for s in review["flagged"]:
            out.append(
                f"| {s['site']} | {s['owner']} | {s['flagged_since']} "
                f"| {'yes' if s['new_this_week'] else ''} | {s['expected_weekly_orders']} "
                f"| {s['reason']} |"
            )
    else:
        out.append("No sites are flagged.")
    out += [
        "",
        f"## Weekly active sites, last {review['trend_weeks']} weeks",
        "",
        "![Weekly active and live sites by week](chart.svg)",
        "",
        "| Week starting | Sites live | Weekly active |",
        "|---|---:|---:|",
    ]
    for t in review["trend"]:
        out.append(f"| {t['week_start']} | {t['sites_live']} | {t['weekly_active']} |")
    return "\n".join(out)


def page(review: dict, summary: str, source: str) -> str:
    f = review["figures"]
    who = (
        "written by a model and passed the number check"
        if source == "model"
        else "filled from a template"
    )
    return "\n".join(
        [
            f"# Weekly review: {_day(f['week_start'])} to {_day(f['week_end'])}",
            "",
            "Sample data: every site, owner and number here is synthetic.",
            "",
            "## Summary",
            "",
            summary,
            "",
            f"*Summary {who}. Every figure below comes from the SQL models.*",
            "",
            tables(review),
            "",
        ]
    )


def figure_count(review: dict) -> dict:
    """Numbers shown in the tables, and whether every one is in the computed figures."""
    result = check(tables(review), review)
    return {"figures": result["numbers"], "unsupported": result["unsupported"]}


def chart_svg(review: dict, width: int = 640, height: int = 260) -> str:
    """Two lines, live sites and weekly active sites, told apart by dash and label, not colour."""
    trend = review["trend"]
    left, right, top, bottom = 48, 120, 16, 36
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [t["sites_live"] for t in trend] + [t["weekly_active"] for t in trend]
    hi = max(values, default=1) or 1
    step = plot_w / max(len(trend) - 1, 1)

    def pts(key):
        return " ".join(
            f"{left + i * step:.1f},{top + plot_h * (1 - t[key] / hi):.1f}"
            for i, t in enumerate(trend)
        )

    def end_y(key):
        return top + plot_h * (1 - trend[-1][key] / hi) if trend else top

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="Live and weekly active sites by week">',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
        'stroke="#666"/>',
        f'<text x="{left - 6}" y="{top + 4}" font-size="11" text-anchor="end">{hi}</text>',
        f'<text x="{left - 6}" y="{top + plot_h}" font-size="11" text-anchor="end">0</text>',
        f'<polyline points="{pts("sites_live")}" fill="none" stroke="#333" stroke-width="2"/>',
        f'<polyline points="{pts("weekly_active")}" fill="none" stroke="#333" stroke-width="2" '
        'stroke-dasharray="6 4"/>',
    ]
    if trend:
        lines += [
            f'<text x="{left + plot_w + 6}" y="{end_y("sites_live") - 4:.1f}" font-size="11">'
            "Live (solid)</text>",
            f'<text x="{left + plot_w + 6}" y="{end_y("weekly_active") + 12:.1f}" '
            'font-size="11">Weekly active (dashed)</text>',
            f'<text x="{left}" y="{height - 10}" font-size="11">{trend[0]["week_start"]}</text>',
            f'<text x="{left + plot_w}" y="{height - 10}" font-size="11" text-anchor="end">'
            f"{trend[-1]['week_start']}</text>",
        ]
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
