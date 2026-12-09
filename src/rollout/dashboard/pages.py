"""The six dashboard pages, built only from results files (and config.yaml for targets).

`build()` returns {file name: HTML}. Nothing here touches the data or the models: the
tracker's view of the sample week is in `results/dashboard.json` (see snapshot.py), and the
evaluation pages read the committed evaluation results.
"""

from __future__ import annotations

from rollout.dashboard.render import STYLE, Src, esc, page, table

S = "results/dashboard.json"
H = "results/heldout_evaluation.json"
M = "results/marking_main.json"
A = "results/actions_evaluation.json"
R = "results/review_full.json"
C = "config.yaml"
FILES = (S, H, M, A, R, C)

HEADLINE = (
    ("Sites contracted", "sites_contracted", None),
    ("Sites live", "sites_live", None),
    ("Went live this week", "sites_went_live_this_week", None),
    ("Still onboarding", "sites_onboarding", None),
    ("Onboarding and past planned go-live", "sites_onboarding_past_planned_go_live", None),
    ("Weekly active sites", "weekly_active_sites", "weekly_active_sites_last_week"),
    ("Weekly active, share of live sites", "weekly_active_pct", None),
    ("Orders", "orders_this_week", "orders_last_week"),
    ("Orders, share of expected", "orders_vs_expected_pct", None),
    ("Sites at risk (flagged)", "sites_flagged", "sites_flagged_last_week"),
    ("Newly flagged this week", "sites_newly_flagged_this_week", None),
    ("No longer flagged", "sites_no_longer_flagged", None),
    ("Median days to first order", "median_days_to_first_order", None),
)


def _sample_line(s: Src) -> str:
    return (
        f"As the tracker saw it on Sunday {s.v(S, 'day', 'date')}, for the week from "
        f"{s.v(S, 'week_start', 'date')}. Synthetic data seed {s.v(S, 'seed')}, "
        f"frozen detector run {s.v(S, 'detector_run', 'text')}."
    )


def _f(s: Src, key: str, kind: str = "n") -> str:
    return s.v(S, f"review.figures.{key}", kind)


def _range(s: Src, file: str, key: str, kind: str, ends: str | None = None) -> str:
    """Mean, then the range. `ends` formats the range ends if they differ from the mean."""
    ends = ends or kind
    lo, hi = s.v(file, key + ".min", ends), s.v(file, key + ".max", ends)
    if kind == "abs1":  # shown as a size, so the ends swap
        if s.get(file, key + ".max") > 0:
            raise ValueError(f"{key} crosses zero; the wording around it assumes it does not")
        lo, hi = hi, lo
    return f"{s.v(file, key + '.mean', kind)} <span class=range>({lo} to {hi})</span>"


def _same_each_run(s: Src, file: str, key: str) -> str:
    lo, hi = s.get(file, key + ".min"), s.get(file, key + ".max")
    if lo == hi:
        return f"{s.v(file, key + '.min')} in every run"
    return f"{s.v(file, key + '.min')} to {s.v(file, key + '.max')}"


def chart(s: Src) -> str:
    """Live and weekly active sites over the trend weeks: solid and dashed lines, each
    labelled in text at its end, so neither relies on colour."""
    trend = s.get(S, "review.trend")
    if not trend:
        return ""
    width, height, left, right, top, bottom = 420, 170, 8, 150, 16, 30
    plot_w, plot_h = width - left - right, height - top - bottom
    hi = max(max(t["sites_live"], t["weekly_active"]) for t in trend) or 1
    step = plot_w / max(len(trend) - 1, 1)

    def y(v):
        return top + plot_h * (1 - v / hi)

    def pts(key):
        return " ".join(f"{left + i * step:.1f},{y(t[key]):.1f}" for i, t in enumerate(trend))

    last = len(trend) - 1
    ex = left + plot_w + 8
    ly, ay = y(trend[-1]["sites_live"]), y(trend[-1]["weekly_active"])
    if abs(ly - ay) < 16:  # keep the two end labels apart
        ly, ay = min(ly, ay) - 8, max(ly, ay) + 8
    return f"""<figure>
<svg viewBox="0 0 {width} {height}" role="img" aria-labelledby="chart-title">
<title id="chart-title">Live sites and weekly active sites by week</title>
<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#555"/>
<polyline points="{pts("sites_live")}" fill="none" stroke="#1d1d1f" stroke-width="2.5"/>
<polyline points="{pts("weekly_active")}" fill="none" stroke="#1d1d1f" stroke-width="2.5" \
stroke-dasharray="7 5"/>
<text x="{ex}" y="{ly + 4:.1f}" font-size="14">Live (solid): \
{s.v(S, f"review.trend.{last}.sites_live", tag="tspan")}</text>
<text x="{ex}" y="{ay + 4:.1f}" font-size="14">Active (dashed): \
{s.v(S, f"review.trend.{last}.weekly_active", tag="tspan")}</text>
<text x="{left}" y="{height - 8}" font-size="13">\
{s.v(S, "review.trend.0.week_start", "date", tag="tspan")}</text>
<text x="{left + plot_w}" y="{height - 8}" font-size="13" text-anchor="end">\
{s.v(S, f"review.trend.{last}.week_start", "date", tag="tspan")}</text>
</svg>
<figcaption>Week starting, over the last {s.v(S, "review.trend_weeks")} weeks. The vertical
scale starts at zero. The table below gives every point.</figcaption>
</figure>
""" + table(
        ["Week starting", "Sites live", "Weekly active"],
        [
            [
                s.v(S, f"review.trend.{i}.week_start", "date"),
                s.v(S, f"review.trend.{i}.sites_live"),
                s.v(S, f"review.trend.{i}.weekly_active"),
            ]
            for i in range(len(trend))
        ],
        "Live and weekly active sites, every point",
        {1, 2},
    )


def owners_table(s: Src) -> str:
    owners = s.get(S, "review.owners")
    rows = [
        [
            s.v(S, f"review.owners.{i}.owner", "text"),
            s.v(S, f"review.owners.{i}.sites_live"),
            s.v(S, f"review.owners.{i}.weekly_active"),
            s.v(S, f"review.owners.{i}.flagged"),
            s.v(S, f"review.owners.{i}.newly_flagged"),
        ]
        for i in range(len(owners))
    ]
    return table(
        ["Owner", "Sites live", "Weekly active", "At risk", "Newly at risk"],
        rows,
        "Sites by owner",
        {1, 2, 3, 4},
    )


def overview(s: Src) -> str:
    tiles = [
        (
            _f(s, "sites_live"),
            f"sites live, of {_f(s, 'sites_contracted')} contracted",
        ),
        (_f(s, "weekly_active_pct", "pctn"), "of live sites active this week"),
        (
            _f(s, "orders_this_week"),
            f"orders this week, {_f(s, 'orders_vs_expected_pct', 'pctn')} of expected",
        ),
        (
            _f(s, "sites_flagged"),
            f'sites <a href="at-risk.html">at risk</a>, '
            f"{_f(s, 'sites_newly_flagged_this_week')} new this week",
        ),
        (
            _f(s, "sites_onboarding_past_planned_go_live"),
            f"of {_f(s, 'sites_onboarding')} onboarding sites past their planned go-live",
        ),
    ]
    tile_html = "".join(
        f'<li><span class="big">{big}</span><span class="label">{label}</span></li>'
        for big, label in tiles
    )
    stages = s.get(S, "stage_counts")
    stage_rows = [
        [s.v(S, f"stage_counts.{i}.stage", "text"), s.v(S, f"stage_counts.{i}.sites")]
        for i in range(len(stages))
    ]
    return f"""<p>Where the rollout stood at the end of the sample week: how many sites are
live and using the product, and who owns the sites that need attention.</p>
<ul class="tiles">{tile_html}</ul>
<h2>Sites by stage</h2>
{table(["Stage", "Sites"], stage_rows, f"All {s.v(S, 'sites_total')} sites by stage", {1})}
<p>The full list is on the <a href="sites.html">Sites</a> page.</p>
<h2>Sites by owner</h2>
{owners_table(s)}
<p>The owner with the longest list that day is shown on the
<a href="actions.html">Action list</a> page.</p>
<h2>Live and weekly active sites</h2>
{chart(s)}
"""


def _at_risk_cell(s: Src, i: int) -> str:
    if not s.get(S, f"sites.{i}.flagged"):
        return "No"
    return (
        f'<span class="flag">At risk</span> since {s.v(S, f"sites.{i}.flagged_since", "date")}: '
        f"{s.v(S, f'sites.{i}.flag_reason', 'text')}"
    )


def sites_page(s: Src) -> str:
    sites = s.get(S, "sites")
    out = [
        f"<p>All {s.v(S, 'sites_total')} sites, grouped by stage. A site the detector has "
        f'flagged says <span class="flag">At risk</span> in the last column, with the main '
        "reason. Sites are in site-code order within each stage.</p>"
    ]
    for si, st in enumerate(s.get(S, "stage_counts")):
        idx = [i for i, x in enumerate(sites) if x["stage"] == st["stage"]]
        heading = (
            f"<h2>{s.v(S, f'stage_counts.{si}.stage', 'text')} "
            f"({s.v(S, f'stage_counts.{si}.sites')})</h2>"
        )
        if st["stage"] == "Live":
            headers = [
                "Site",
                "Group",
                "Owner",
                "Live since",
                "Active this week",
                "Orders this week",
                "Expected a week",
                "At risk",
            ]
            rows = [
                [
                    s.v(S, f"sites.{i}.site", "text"),
                    s.v(S, f"sites.{i}.group", "text"),
                    s.v(S, f"sites.{i}.owner", "text"),
                    s.v(S, f"sites.{i}.live_since", "date"),
                    s.v(S, f"sites.{i}.weekly_active", "yesno"),
                    s.v(S, f"sites.{i}.orders_this_week"),
                    s.v(S, f"sites.{i}.expected_weekly_orders"),
                    _at_risk_cell(s, i),
                ]
                for i in idx
            ]
            numeric = {5, 6}
        else:
            headers = ["Site", "Group", "Owner", "Planned go-live", "Expected a week", "At risk"]
            rows = [
                [
                    s.v(S, f"sites.{i}.site", "text"),
                    s.v(S, f"sites.{i}.group", "text"),
                    s.v(S, f"sites.{i}.owner", "text"),
                    s.v(S, f"sites.{i}.planned_go_live", "date"),
                    s.v(S, f"sites.{i}.expected_weekly_orders"),
                    _at_risk_cell(s, i),
                ]
                for i in idx
            ]
            numeric = {4}
        out.append(heading + table(headers, rows, f"Sites: {esc(st['stage'])}", numeric))
    return "\n".join(out)


def at_risk_page(s: Src) -> str:
    flagged = s.get(S, "review.flagged")
    rows = [
        [
            s.v(S, f"review.flagged.{i}.site", "text"),
            s.v(S, f"review.flagged.{i}.owner", "text"),
            s.v(S, f"review.flagged.{i}.flagged_since", "date"),
            s.v(S, f"review.flagged.{i}.new_this_week", "yesno"),
            s.v(S, f"review.flagged.{i}.expected_weekly_orders"),
            s.v(S, f"review.flagged.{i}.reason", "text"),
        ]
        for i in range(len(flagged))
    ]
    return f"""<p>{_f(s, "sites_flagged")} sites were flagged by the frozen detector on the
Sunday: {_f(s, "sites_newly_flagged_this_week")} newly this week, and
{_f(s, "sites_no_longer_flagged")} dropped off the list since the week before. Newly flagged
sites come first, then the sites with the most orders at stake.</p>
{
        table(
            ["Site", "Owner", "Flagged since", "New this week", "Expected a week", "Main reason"],
            rows,
            "Sites at risk",
            {4},
        )
    }
<p>How well the detector does on data it was not built on is on the
<a href="results.html">Results</a> page: it misses some stalling sites and raises some false
alarms.</p>
"""


def actions_page(s: Src) -> str:
    items = s.get(S, "actions")
    lis = []
    for i in range(len(items)):
        k = f"actions.{i}"
        lis.append(
            f'<li><span class="rank">{s.v(S, k + ".rank")}.</span>'
            f"<strong>{s.v(S, k + '.site', 'text')}</strong> "
            f"({s.v(S, k + '.when', 'text')}, flagged since "
            f"{s.v(S, k + '.flagged_since', 'date')})<br>"
            f"Why: {s.v(S, k + '.reasons.0', 'text')}.<br>"
            f"At stake: {s.v(S, k + '.expected_weekly_orders')} orders a week expected.<br>"
            f"Next step: {s.v(S, k + '.next_step', 'text')}</li>"
        )
    lists = s.get(S, "action_lists")
    rows = [
        [s.v(S, f"action_lists.{i}.owner", "text"), s.v(S, f"action_lists.{i}.items")]
        for i in range(len(lists))
    ]
    return f"""<p>What {s.v(S, "action_owner", "text")} would see on
{s.v(S, "day", "date")}: every flagged site they own, ranked. Sites whose flag began in the
last week come first, then the sites with the most orders at stake. Each item has the main
reason and one next step.</p>
<h2>{s.v(S, "action_owner", "text")}'s list</h2>
<ol class="actions">
{"".join(lis)}
</ol>
<h2>Every owner's list that day</h2>
{table(["Owner", "Items"], rows, "Action list length by owner", {1})}
"""


def review_page(s: Src) -> str:
    who = (
        "Written by a model from the figures below, and passed the number check: every "
        "number in it matches a computed figure."
        if s.get(S, "summary_source") == "model"
        else "Filled from a template, because no model summary passed the number check."
    )
    rows = [
        [
            label,
            _f(s, key, "pctn" if key.endswith("_pct") else "n"),
            _f(s, last) if last else "",
        ]
        for label, key, last in HEADLINE
    ]
    return f"""<p>The weekly review for the week from {_f(s, "week_start", "date")} to
{_f(s, "week_end", "date")}. Every table and the chart come from the SQL models.</p>
<h2>Summary</h2>
<div class="summary" data-checked="review">
<p>{esc(s.get(S, "summary"))}</p>
</div>
<p class="when">{who}</p>
<h2>Headline figures</h2>
{table(["Figure", "This week", "Last week"], rows, "Headline figures", {1, 2})}
<h2>Owners</h2>
{owners_table(s)}
<p>The flagged sites, with reasons, are on the <a href="at-risk.html">At risk</a> page.</p>
<h2>Live and weekly active sites</h2>
{chart(s)}
"""


def results_page(s: Src) -> str:
    h1_rows = [
        [
            "Recall: share of stalling sites caught",
            f"at least {s.v(C, 'hypotheses.h1.recall_min', 'pct')}",
            _range(s, H, "across_seeds.detector_recall", "pct"),
            _range(s, H, "across_seeds.baseline_recall", "pct"),
        ],
        [
            "Precision: share of flagged sites really stalling",
            f"at least {s.v(C, 'hypotheses.h1.precision_min', 'pct')}",
            _range(s, H, "across_seeds.detector_precision", "pct"),
            _range(s, H, "across_seeds.baseline_precision", "pct"),
        ],
    ]
    mark_rows = [
        [
            name,
            s.v(M, f"{key}.marked_at_risk"),
            s.v(M, f"{key}.correct_at_risk"),
            s.v(M, f"{key}.recall", "pct"),
            s.v(M, f"{key}.precision", "pct"),
        ]
        for name, key in (
            ("AI assistant, owner reviewed", "assistant"),
            ("Frozen detector", "detector"),
            ("Baseline rule", "baseline"),
        )
    ]
    act = "heldout.across_seeds"
    act_rows = [
        ["The action list's order", _range(s, A, f"{act}.new_real_in_top3_action_list", "pct1")],
        ["Biggest site first", _range(s, A, f"{act}.new_real_in_top3_size_only", "pct1")],
        ["Site-code order", _range(s, A, f"{act}.new_real_in_top3_site_code", "pct1")],
    ]
    h3_rows = [
        [
            "Figures produced from the data, per review",
            _range(s, R, "figures_per_review", "d1", "n"),
        ],
        [
            "Unsupported numbers in the model's summaries, per run",
            _same_each_run(s, R, "unsupported_per_run"),
        ],
        [
            "Summaries rejected, per run",
            _same_each_run(s, R, "rejected_per_run"),
        ],
        ["Unsupported numbers, template summary", s.v(R, "template.unsupported_numbers")],
        ["Model cost per review", _range(s, R, "cost_per_review_gbp", "gbp3")],
    ]
    return f"""<p>What was measured, and whether each hypothesis held. Ranges are the lowest
and highest across data seeds or repeated runs; the first figure is the mean.</p>

<h2>H1: the detector catches stalling sites</h2>
<p>Verdict: <span class="verdict">{s.v(H, "verdict.h1_met", "met")}</span>. The frozen
detector was run once on {s.v(H, "seeds", "len")} held-out data seeds, built from the
owner's failure stories after it was frozen.</p>
{
        table(
            ["Measure", "Target", "Detector", "Baseline rule"],
            h1_rows,
            "Held-out results",
            set(),
        )
    }
<p>The baseline rule flags a live site after {s.v(C, "baseline.no_orders_days")} days
with no orders.</p>

<h2>H2: the detector warns earlier than the baseline</h2>
<p>Verdict: <span class="verdict">{s.v(H, "verdict.h2_met", "met")}</span>. The target was
a median of at least {s.v(C, "hypotheses.h2.lead_days_min")} more days of warning. Across
all the sites each one caught, the detector's warning came
{_range(s, H, "across_seeds.extra_warning_days", "abs1")} days later than the baseline's, as it
catches many sites the baseline never does, and catches them late. On the sites both catch,
the detector is earlier by a median of
{_range(s, H, "across_seeds.median_extra_warning_same_sites", "d1")} days.</p>

<h2>A person against the detector</h2>
<p>A blind sample of {s.v(M, "timelines")} site timelines, of which
{s.v(M, "truly_at_risk")} were really stalling.</p>
{
        table(
            ["Marked by", "Marked at risk", "Correct", "Recall", "Precision"],
            mark_rows,
            "Blind marking",
            {1, 2, 3, 4},
        )
    }

<h2>The action list puts new problems first</h2>
<p>Share of real problems in the owner's top three on the day each is first flagged,
held-out seeds:</p>
{table(["Ranking", "Real problems in the top three"], act_rows, "Action list order", set())}

<h2>H3: the weekly review uses only computed numbers</h2>
<p>Verdict: <span class="verdict">{s.v(R, "h3.model_alone_held", "held")}</span>.
{s.v(R, "weeks", "len")} weekly reviews, each summarised in {s.v(R, "model_runs", "len")}
separate model runs; a summary with any number the figures do not
hold is rejected and the template is shown instead.</p>
{table(["Measure", "Result"], h3_rows, "Weekly review results", set())}

<h2>About these results</h2>
<p>All the data is synthetic. The results show whether the method works on the patterns
built into the generator and the held-out stories. They do not show it would work on any
real customer base.</p>
"""


def build() -> dict[str, str]:
    s = Src(FILES)
    line = _sample_line(s)
    bodies = {
        "index.html": ("Rollout overview", overview(s)),
        "sites.html": ("Sites", sites_page(s)),
        "at-risk.html": ("Sites at risk", at_risk_page(s)),
        "actions.html": ("Daily action list", actions_page(s)),
        "review.html": ("Weekly review", review_page(s)),
        "results.html": ("Evaluation results", results_page(s)),
    }
    lines = {name: line for name in bodies}
    lines["results.html"] = (
        f"Measured on held-out seeds the detector was not built on, and on the weekly reviews "
        f"of seed {s.v(R, 'seed')}. Frozen detector run {s.v(H, 'detector_run', 'text')}."
    )
    out = {name: page(name, title, body, lines[name]) for name, (title, body) in bodies.items()}
    out["style.css"] = STYLE
    out[".nojekyll"] = ""
    return out
