"""Command line entry point: `rollout <command>`."""

from __future__ import annotations

import argparse
import os
import sys

from rollout.config import load_config


def cmd_preflight(_: argparse.Namespace) -> int:
    from rollout import llm
    from rollout.costs import spent_gbp, write_costs_doc

    cfg = load_config()
    present = [v for v in llm.KEY_VARIABLES if os.environ.get(v)]
    if not present:
        print(f"FAIL: no API key. Set one of: {', '.join(llm.KEY_VARIABLES)}.")
        return 1
    cap = cfg["budget"]["cap_gbp"]
    if spent_gbp() >= cap:
        print(f"FAIL: ledger total has reached the £{cap:.2f} cap. Ask before spending more.")
        return 1
    reply = llm.call(
        "preflight",
        system="You are a connectivity check.",
        user="Reply with the single word OK.",
        effort="low",
        max_tokens=1000,
    )
    gbp = reply.usage.usd * cfg["usd_to_gbp"]
    total = write_costs_doc()
    ok = reply.stop_reason == "end_turn" and "OK" in reply.text.upper()
    print(f"{'OK' if ok else 'FAIL'}: preflight call returned {reply.text.strip()!r}")
    print(f"  key variable: {present[0]}")
    print(f"  model requested: {cfg['models']['summary']}; served by: {reply.served_by}")
    print(f"  tokens: {reply.usage.input_tokens} in, {reply.usage.output_tokens} out")
    print(f"  cost: £{gbp:.5f} (${reply.usage.usd:.5f}); ledger total £{total:.4f} of £{cap:.2f}")
    return 0 if ok else 1


def cmd_costs(_: argparse.Namespace) -> int:
    from rollout.costs import write_costs_doc

    total = write_costs_doc()
    print(f"Wrote docs/COSTS.md. Total spend £{total:.4f}.")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    import json

    from rollout.config import repo_path
    from rollout.generator import generate

    cfg = load_config()
    seeds = args.seeds or cfg["generator"]["dev_seeds"]
    summaries = []
    for seed in seeds:
        summary = generate(seed)
        summaries.append(summary)
        print(
            f"seed {seed}: {summary['sites']} sites in {summary['groups']} groups, "
            f"{summary['stalled']} stalled ({summary['stalled_onboarding']} onboarding, "
            f"{summary['stalled_live']} live), {summary['undecided']} undecided"
        )
    if not args.seeds:  # the development set: refresh the committed summary
        path = repo_path(cfg["paths_data"]["summary"])
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(summarise_seeds(summaries), indent=1) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {path.relative_to(repo_path('.')).as_posix()}")
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    import json

    import duckdb

    from rollout.config import repo_path
    from rollout.tracker.load import load_raw, raw_dir
    from rollout.tracker.models import build_models, data_end_date
    from rollout.tracker.summary import summarise_across, summarise_models

    cfg = load_config()
    seeds = args.seeds or cfg["generator"]["dev_seeds"]
    warehouse = repo_path(cfg["paths_tracker"]["warehouse"])
    warehouse.mkdir(parents=True, exist_ok=True)
    per_seed = []
    for seed in seeds:
        if not raw_dir(seed).exists():
            print(f"seed {seed}: no raw data; run `rollout generate --seeds {seed}` first")
            return 1
        db = warehouse / f"seed_{seed}.duckdb"
        db.unlink(missing_ok=True)
        con = duckdb.connect(str(db))
        build_models(load_raw(raw_dir(seed), con))
        summary = {"seed": seed} | summarise_models(con)
        con.close()
        per_seed.append(summary)
        print(
            f"seed {seed}: {summary['live_sites']} of {summary['sites']} sites live, "
            f"median {summary['median_days_to_go_live']} days to go-live, "
            f"{summary['activated_share_of_live']:.0%} of live sites activated"
        )
    if not args.seeds:  # the development set: refresh the committed summary
        out = {
            "as_of": data_end_date().isoformat(),
            "seeds": seeds,
            "across_seeds": summarise_across(per_seed),
            "per_seed": per_seed,
        }
        path = repo_path(cfg["paths_tracker"]["summary"])
        path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote {path.relative_to(repo_path('.')).as_posix()}")
    return 0


def cmd_evaluate_dev(args: argparse.Namespace) -> int:
    from rollout.evaluation.devruns import (
        evaluate_run,
        load_runs,
        write_comparison,
        write_result,
    )

    cfg = load_config()
    seeds = cfg["generator"]["dev_seeds"]
    runs = load_runs()
    wanted = [r["id"] for r in runs] if args.all else (args.run or [runs[-1]["id"]])
    unknown = set(wanted) - {r["id"] for r in runs}
    if unknown:
        print(f"Unknown run(s): {', '.join(sorted(unknown))}")
        return 1
    cons: dict = {}
    for run in runs:
        if run["id"] not in wanted:
            continue
        result = evaluate_run(run, seeds, cons)
        write_result(result)
        a = result["across_seeds"]

        def fmt(m, pct=True):
            if m["mean"] is None:
                return "n/a"
            f = (lambda x: f"{x:.0%}") if pct else (lambda x: f"{x:g}")
            return f"{f(m['mean'])} ({f(m['min'])}-{f(m['max'])})"

        print(
            f"{run['id']} {run['change']}\n"
            f"  caught {fmt(a['recall'])} · correct {fmt(a['precision'])} · "
            f"median warning {fmt(a['median_warning_days'], pct=False)} days\n"
            f"  missed {a['missed_by_scenario']}\n"
            f"  false alarms {a['false_alarms_by_scenario']}"
        )
    comparison = write_comparison()
    if comparison:
        c = comparison["across_seeds"]
        print(
            f"Baseline {comparison['baseline_run']} vs detector {comparison['detector_run']} "
            f"(dev seeds): {c['extra_warning_days']['mean']:+.1f} days more warning; "
            f"met on dev: {comparison['met_on_dev']}"
        )
    return 0


def cmd_evaluate_heldout(_: argparse.Namespace) -> int:
    from rollout.evaluation.heldout import RESULT, run

    out = run()
    a, v = out["across_seeds"], out["verdict"]

    def fmt(m, pct=True):
        if m["mean"] is None:
            return "n/a"
        f = (lambda x: f"{x:.0%}") if pct else (lambda x: f"{x:+.1f}")
        return f"{f(m['mean'])} (range {f(m['min'])} to {f(m['max'])})"

    print(f"Held-out seeds {out['seeds']}, run once.")
    print(
        f"Baseline {out['baseline_run']}: recall {fmt(a['baseline_recall'])}, "
        f"precision {fmt(a['baseline_precision'])}"
    )
    print(
        f"Detector {out['detector_run']}: recall {fmt(a['detector_recall'])}, "
        f"precision {fmt(a['detector_precision'])}"
    )
    print(f"Extra warning over the baseline: {fmt(a['extra_warning_days'], pct=False)} days")
    print(
        f"H1 met: {v['h1_met']} (recall {v['h1_recall_met']}, precision "
        f"{v['h1_precision_met']}); H2 met: {v['h2_met']}"
    )
    print(f"Wrote {RESULT}")
    return 0


def cmd_marking_pack(_: argparse.Namespace) -> int:
    from rollout.evaluation.marking import OUT_DIR, build_packs

    for name, n in build_packs().items():
        print(f"{name}: {n} timelines -> {OUT_DIR}/{name}.html")
    return 0


def cmd_score_marks(args: argparse.Namespace) -> int:
    from rollout.evaluation.marking import score_marks

    out = score_marks(args.pack)
    for who in (out["marked_by"], "detector", "baseline"):
        r = out[who]
        print(
            f"{who}: {r['correct_at_risk']} of {out['truly_at_risk']} at-risk sites caught, "
            f"{r['marked_at_risk']} marked at risk, accuracy {r['accuracy']:.0%}"
        )
    print(f"Wrote results/marking_{args.pack}.json")
    return 0


def cmd_actions(args: argparse.Namespace) -> int:
    import datetime as dt

    from rollout.actions import action_list, build_actions, describe
    from rollout.evaluation.actions import tracker_con
    from rollout.evaluation.devruns import frozen_params
    from rollout.tracker.detect import run_detector

    params = frozen_params()
    con = tracker_con(args.seed)
    run_detector(con, params)
    build_actions(con, params)
    day = dt.date.fromisoformat(args.day)
    owners = con.execute("SELECT owner_id, name FROM raw_owners ORDER BY owner_id").fetchall()
    for owner_id, name in owners:
        if args.owner and owner_id != args.owner:
            continue
        items = action_list(con, owner_id, day)
        print(f"{name} ({owner_id}), {day}: {len(items)} site(s) need action")
        for item in items:
            print(f"  {describe(item)}")
    return 0


def cmd_evaluate_actions(_: argparse.Namespace) -> int:
    from rollout.evaluation.actions import RESULT, evaluate, measure_rule_precision

    measure_rule_precision()
    out = evaluate()
    a = out["heldout"]["across_seeds"]
    print(f"held-out: flagged site-days in the owner's top ten {a['top_ten_share']['mean']:.1%}")
    print(
        "held-out: real problems in the top three on their first flag day "
        f"{a['new_real_in_top3_action_list']['mean']:.1%} "
        f"(size only {a['new_real_in_top3_size_only']['mean']:.1%})"
    )
    print(f"Wrote {RESULT}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    import datetime as dt

    from rollout.config import repo_path
    from rollout.evaluation.devruns import frozen_params
    from rollout.review.figures import week_con, weekly_figures
    from rollout.review.render import chart_svg, page
    from rollout.review.summary import choose, model_summary

    week = dt.date.fromisoformat(args.week)
    con = week_con(args.seed, week + dt.timedelta(days=6), frozen_params())
    review = weekly_figures(con, week)
    model = model_summary(review, "review-adhoc") if args.model else None
    if model and not model["check"]["passed"]:
        print(f"Model summary rejected; unsupported: {model['check']['unsupported']}")
    summary, source = choose(review, model)
    folder = repo_path(f"reviews/seed_{args.seed}/{week.isoformat()}")
    folder.mkdir(parents=True, exist_ok=True)
    text = page(review, summary, source)
    (folder / "README.md").write_text(text, encoding="utf-8", newline="\n")
    (folder / "chart.svg").write_text(chart_svg(review), encoding="utf-8", newline="\n")
    print(summary)
    print(f"Wrote {folder}")
    return 0


def cmd_dashboard(_: argparse.Namespace) -> int:
    from rollout.dashboard.build import verify, write_site
    from rollout.dashboard.snapshot import OUT, write_snapshot
    from rollout.evaluation.devruns import frozen_params

    snap = write_snapshot(frozen_params())
    print(f"Wrote {OUT}: seed {snap['seed']}, week from {snap['week_start']}")
    pages = write_site()
    problems = verify(pages)
    for p in problems:
        print(p)
    if problems:
        print(f"FAIL: {len(problems)} problems on the dashboard.")
        return 1
    print(f"Wrote {len(pages)} files to docs/; every number traces to its source.")
    return 0


def cmd_evaluate_review(args: argparse.Namespace) -> int:
    from rollout import llm
    from rollout.evaluation.review import BudgetReached, run_stage

    # Replies already in runs/review_<stage>.jsonl are re-checked without a key; a key is
    # needed only for replies not yet made.
    for stage in args.stages or ["trial", "full"]:
        try:
            out = run_stage(stage)
        except llm.MissingApiKey:
            print(f"FAIL: {stage} needs new model replies and there is no API key.")
            return 1
        except BudgetReached as e:
            print(f"STOPPED: {e}. Ask before spending more.")
            return 1
        _print_review(stage, out)
    return 0


def _print_review(stage: str, out: dict) -> None:
    print(f"{stage}: {len(out['weeks'])} weeks, seed {out['seed']}")
    print(f"  figures per review {out['figures_per_review']}")
    print(f"  template unsupported numbers {out['template']['unsupported_numbers']}")
    for r in out["model_runs"]:
        print(
            f"  run {r['run']}: {r['unsupported_numbers']} unsupported numbers, "
            f"{r['summaries_rejected']} of {r['summaries']} rejected, £{r['gbp']:.4f}"
        )
        for f in r["failures"]:
            print(f"    {f['week']}: {f['unsupported']}")
    print(f"  cost per review £{out['cost_per_review_gbp']['mean']:.4f}")
    print(f"Wrote results/review_{stage}.json")


def summarise_seeds(summaries: list[dict]) -> dict:
    keys = ["sites", "groups", "live_at_end", "stalled", "stalled_onboarding", "stalled_live"]
    keys += ["undecided", "stall_scenarios", "stall_scenarios_meeting_definition"]
    keys += ["unplanned_stalls"]
    agg = {}
    for k in keys:
        vals = [s[k] for s in summaries]
        agg[k] = {"mean": round(sum(vals) / len(vals), 1), "min": min(vals), "max": max(vals)}
    met = sum(s["stall_scenarios_meeting_definition"] for s in summaries)
    planned = sum(s["stall_scenarios"] for s in summaries)
    agg["stall_scenarios_meeting_definition_share"] = round(met / planned, 3)
    return {"seeds": [s["seed"] for s in summaries], "across_seeds": agg, "per_seed": summaries}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(prog="rollout", description="Customer Rollout Tracker")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight", help="one minimal paid model call to check the key and model")
    sub.add_parser("costs", help="regenerate docs/COSTS.md from the cost ledger")
    gen = sub.add_parser("generate", help="generate synthetic data (default: the dev seeds)")
    gen.add_argument("--seeds", type=int, nargs="*", help="seeds to generate")
    mod = sub.add_parser("models", help="build the SQL models (default: the dev seeds)")
    mod.add_argument("--seeds", type=int, nargs="*", help="seeds to build")
    ev = sub.add_parser("evaluate-dev", help="score detector runs on the dev seeds (default: last)")
    ev.add_argument("--run", nargs="*", help="run ids from runs/detector_runs.yaml")
    ev.add_argument("--all", action="store_true", help="rerun every logged run")
    sub.add_parser(
        "evaluate-heldout", help="the held-out test: frozen detector and baseline, once each"
    )
    sub.add_parser("marking-pack", help="build the blind-marking pages from the held-out seeds")
    sm = sub.add_parser("score-marks", help="score the owner's blind marks for a pack")
    sm.add_argument("pack", choices=["trial", "main"])
    act = sub.add_parser("actions", help="print each owner's ranked action list for one day")
    act.add_argument("--seed", type=int, required=True)
    act.add_argument("--day", required=True, help="YYYY-MM-DD")
    act.add_argument("--owner", help="owner id, e.g. O1 (default: all owners)")
    sub.add_parser(
        "evaluate-actions", help="measure the action lists on the held-out and dev seeds"
    )
    rv = sub.add_parser("review", help="write the weekly review for one week")
    rv.add_argument("--seed", type=int, required=True)
    rv.add_argument("--week", required=True, help="the Monday, YYYY-MM-DD")
    rv.add_argument("--model", action="store_true", help="paid: ask the model for the summary")
    er = sub.add_parser(
        "evaluate-review",
        help="weekly summary trial and full run (paid only for replies not yet stored)",
    )
    er.add_argument("stages", nargs="*", choices=["trial", "full"], help="default: both")
    sub.add_parser("dashboard", help="write the static dashboard into docs/ and check it")
    args = ap.parse_args(argv)
    commands = {
        "preflight": cmd_preflight,
        "costs": cmd_costs,
        "generate": cmd_generate,
        "models": cmd_models,
        "evaluate-dev": cmd_evaluate_dev,
        "evaluate-heldout": cmd_evaluate_heldout,
        "marking-pack": cmd_marking_pack,
        "score-marks": cmd_score_marks,
        "actions": cmd_actions,
        "evaluate-actions": cmd_evaluate_actions,
        "review": cmd_review,
        "evaluate-review": cmd_evaluate_review,
        "dashboard": cmd_dashboard,
    }
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
