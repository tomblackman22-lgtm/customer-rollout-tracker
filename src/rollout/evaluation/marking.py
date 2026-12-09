"""Blind marking packs: site timelines the owner marks "at risk" or "not at risk".

`rollout marking-pack` picks a trial pack of 5 and a main pack of 30 held-out sites, each
with a cut-off date, and writes a self-contained page per pack (tools/mark.html with the
timelines embedded). The page shows only what the tracker could see up to the cut-off:
milestones as recorded by then, orders, logins per user, tickets, the site's group and the
whole market's ordering. It holds no ground truth and no scenario names. Sites are shown
under random labels; `heldout/marking/key.json` maps labels back to sites for scoring.

Rules fixed before any marks exist (see heldout/MARKING.md):
- A site is truly at risk at its cut-off if it stalls with a stall date from
  `latest_useful_days` before the cut-off to `earliest_useful_days` after it, the same
  window the detector's flags are scored against.
- The detector (or baseline) says "at risk" if it flagged the site on any of the
  `DETECTOR_LOOKBACK_DAYS` days up to and including the cut-off.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import statistics

import duckdb

from rollout.config import load_config, repo_path
from rollout.groundtruth import read_truth

TEMPLATE = "tools/mark.html"
OUT_DIR = "heldout/marking"
DETECTOR_LOOKBACK_DAYS = 7
# Sites per pack: (stalled, story false alarm, healthy).
MIX = {"trial": (2, 2, 1), "main": (12, 12, 6)}
LABEL_CHARS = "ACDEFHJKLMNPRTUVWXY3479"


def _d(x) -> dt.date:
    return (
        x
        if isinstance(x, dt.date) and not isinstance(x, dt.datetime)
        else (x.date() if isinstance(x, dt.datetime) else dt.date.fromisoformat(str(x)[:10]))
    )


def cutoff_for(
    rng: random.Random,
    s: dict,
    go_live: dt.date | None,
    contract: dt.date,
    end: dt.date,
    version: int = 1,
) -> dt.date:
    """A cut-off near the moment that matters for the site, so the page cannot be read by
    where the cut-off falls.

    Version 1 (the trial): around the stall date or the false-alarm event, either side.
    Version 2 (the main pack, after the trial): always after it, so something has started
    to show. Stalls: 7 to 28 days after the stall date. Story false alarms: during or just
    after their event. Healthy sites: anywhere after the first month, in both versions.
    """
    if version == 2:
        return _cutoff_v2(rng, s, go_live, contract, end)
    sc, p = s["scenario"], s["params"]
    if s["stalls"]:
        c = _d(s["stall_date"]) + dt.timedelta(days=rng.randint(-21, 21))
    elif sc == "ho_refit":
        c = _d(p["start"]) + dt.timedelta(days=rng.randint(-7, 21))
    elif sc == "ho_champion_leaves":
        c = _d(p["start"]) + dt.timedelta(days=rng.randint(0, 28))
    elif sc == "ho_noisy_starter" and go_live:
        c = go_live + dt.timedelta(days=rng.randint(0, 28))
    elif sc == "ho_shared_login" and go_live:
        c = go_live + dt.timedelta(days=rng.randint(-14, 60))
    else:
        lo = contract + dt.timedelta(days=30)
        c = lo + dt.timedelta(days=rng.randint(0, max(0, (end - lo).days)))
    return max(contract + dt.timedelta(days=14), min(c, end))


def _cutoff_v2(rng, s, go_live, contract, end) -> dt.date:
    sc, p = s["scenario"], s["params"]
    days = lambda a, b: dt.timedelta(days=rng.randint(a, b))  # noqa: E731
    if s["stalls"]:
        c = _d(s["stall_date"]) + days(7, 28)
    elif sc == "ho_refit":
        c = _d(p["start"]) + days(3, 21)
    elif sc == "ho_champion_leaves":
        c = _d(p["start"]) + days(7, 28)
    elif sc == "ho_noisy_starter" and go_live:
        c = go_live + days(7, 28)
    elif sc == "ho_shared_login" and go_live:
        c = go_live + days(7, 60)
    else:
        lo = contract + dt.timedelta(days=30)
        c = lo + dt.timedelta(days=rng.randint(0, max(0, (end - lo).days)))
    return max(contract + dt.timedelta(days=14), min(c, end))


# The main pack was rebuilt after the trial with version-2 cut-offs and a fresh sample that
# leaves out the trial sites and the first main sample (heldout/MARKING.md). The sites of
# that first main sample, which nobody marked, are listed so the fresh sample avoids them.
MAIN_VERSION = 2
FIRST_MAIN_SAMPLE = "heldout/marking/first_main_sample.json"


def choose(seeds: list[int]) -> dict[str, list[tuple[int, dict]]]:
    rng = random.Random("marking-sample")
    classes: dict[str, list] = {"stalled": [], "story": [], "healthy": []}
    for seed in seeds:
        for s in read_truth(seed)["sites"]:
            if s["stalls"] is None or s["site_id"] == "S0001":
                continue
            key = (
                "stalled" if s["stalls"] else ("healthy" if s["scenario"] == "healthy" else "story")
            )
            classes[key].append((seed, s))
    for v in classes.values():
        rng.shuffle(v)
    packs = {}
    for name, mix in MIX.items():
        picked = []
        for key, n in zip(("stalled", "story", "healthy"), mix, strict=True):
            picked += [classes[key].pop() for _ in range(n)]
        rng.shuffle(picked)
        packs[name] = picked
    # Fresh main sample, drawn after the trial from what is left.
    avoid = {(k["seed"], k["site_id"]) for k in _first_main_sample()}
    rng2 = random.Random("marking-sample-main-2")
    pool = {
        k: sorted(
            (x for x in v if (x[0], x[1]["site_id"]) not in avoid),
            key=lambda x: (x[0], x[1]["site_id"]),
        )
        for k, v in classes.items()
    }
    picked = []
    for key, n in zip(("stalled", "story", "healthy"), MIX["main"], strict=True):
        picked += rng2.sample(pool[key], n)
    rng2.shuffle(picked)
    packs["main"] = picked
    return packs


def _first_main_sample() -> list[dict]:
    path = repo_path(FIRST_MAIN_SAMPLE)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


_MARKET: dict[int, dict] = {}


def _market(con: duckdb.DuckDBPyConnection) -> dict[dt.date, float]:
    if id(con) not in _MARKET:
        rows = con.execute(
            """
            WITH first AS (SELECT site_id, min(day) AS d FROM stg_orders GROUP BY site_id),
            wk AS (
              SELECT o.site_id, date_trunc('week', o.day)::DATE AS monday, count(*) AS n
              FROM stg_orders o GROUP BY ALL)
            SELECT wk.monday, median(wk.n / s.expected_weekly_orders)
            FROM wk JOIN stg_sites s USING (site_id) JOIN first f USING (site_id)
            WHERE f.d <= wk.monday - 28
            GROUP BY wk.monday
            """
        ).fetchall()
        _MARKET[id(con)] = {_d(m): round(v, 2) for m, v in rows}
    return _MARKET[id(con)]


def timeline(con: duckdb.DuckDBPyConnection, site_id: str, cutoff: dt.date) -> dict:
    """Everything the tracker could see about one site up to and including the cut-off."""
    q = lambda sql, *a: con.execute(sql, [site_id, *a]).fetchall()  # noqa: E731
    site = con.execute(
        "SELECT group_id, size_band, expected_weekly_orders, planned_go_live, "
        "group_contract_signed FROM stg_sites WHERE site_id = ?",
        [site_id],
    ).fetchone()
    group_id, band, expected, planned, group_contract = site
    ms = q(
        "SELECT milestone, occurred_on FROM stg_milestones WHERE site_id = ? "
        "AND first_recorded_at::DATE <= ? ORDER BY occurred_on",
        cutoff,
    )
    milestones = [{"name": m, "date": _d(d).isoformat()} for m, d in ms]
    contract = next((_d(d) for m, d in ms if m == "contract_signed"), _d(group_contract))
    start = contract - dt.timedelta(days=contract.weekday())  # Monday of the contract week
    weeks = (cutoff - start).days // 7 + 1

    def week(day) -> int:
        return (_d(day) - start).days // 7

    orders = [0] * weeks
    for (day,) in q("SELECT day FROM stg_orders WHERE site_id = ? AND day <= ?", cutoff):
        if _d(day) >= start:
            orders[week(day)] += 1
    users = []
    for uid, invited, role in q(
        "SELECT user_id, invited_on, role FROM stg_users WHERE site_id = ? AND invited_on <= ? "
        "ORDER BY invited_on, user_id",
        cutoff,
    ):
        days = [0] * weeks
        for (day,) in con.execute(
            "SELECT day FROM stg_logins WHERE site_id = ? AND user_id = ? AND day <= ?",
            [site_id, uid, cutoff],
        ).fetchall():
            if _d(day) >= start:
                days[week(day)] += 1
        users.append({"role": role, "invited": _d(invited).isoformat(), "login_days": days})
    tickets = []
    for opened, closed, cat, sev in q(
        "SELECT opened_at, closed_at, category, severity FROM stg_tickets WHERE site_id = ? "
        "AND opened_at::DATE <= ? ORDER BY opened_at",
        cutoff,
    ):
        shut = closed is not None and _d(closed) <= cutoff
        tickets.append(
            {
                "opened": _d(opened).isoformat(),
                "closed": _d(closed).isoformat() if shut else None,
                "category": cat,
                "severity": sev,
            }
        )
    # The group: sister sites live by the cut-off, their ordering against expected over the
    # last 28 days, and billing tickets at sister sites in the last 14 days.
    lo28, lo14 = cutoff - dt.timedelta(days=27), cutoff - dt.timedelta(days=13)
    sisters = con.execute(
        """
        SELECT s.site_id, s.expected_weekly_orders,
               (SELECT count(*) FROM stg_orders o WHERE o.site_id = s.site_id
                  AND o.day BETWEEN ? AND ?) AS orders_28d,
               (SELECT min(o.day) FROM stg_orders o WHERE o.site_id = s.site_id) AS first_order,
               (SELECT count(*) FROM stg_tickets t WHERE t.site_id = s.site_id
                  AND t.category = 'billing' AND t.opened_at::DATE BETWEEN ? AND ?) AS billing
        FROM stg_sites s WHERE s.group_id = ? AND s.site_id <> ?
        """,
        [lo28, cutoff, lo14, cutoff, group_id, site_id],
    ).fetchall()
    live = [r for r in sisters if r[3] is not None and _d(r[3]) <= lo28]
    ratios = [r[2] / (4 * r[1]) for r in live if r[1]]
    # The market: median orders against expected each week, over sites live 28+ days.
    full = _market(con)
    market = []
    for k in range(weeks):
        monday = start + dt.timedelta(days=7 * k)
        partial = k == weeks - 1 and (cutoff - start).days % 7 != 6
        market.append(None if partial else full.get(monday))
    return {
        "size_band": band,
        "expected_weekly_orders": expected,
        "planned_go_live": _d(planned).isoformat(),
        "window_start": start.isoformat(),
        "cutoff": cutoff.isoformat(),
        "last_week_days": (cutoff - start).days % 7 + 1,
        "milestones": milestones,
        "orders_by_week": orders,
        "users": users,
        "tickets": tickets,
        "group": {
            "sister_sites": len(sisters),
            "sister_sites_live": len(live),
            "sister_median_orders_vs_expected_28d": (
                round(statistics.median(ratios), 2) if ratios else None
            ),
            "sister_billing_tickets_14d": sum(r[4] for r in sisters),
            "sister_sites_with_billing_tickets_14d": sum(r[4] > 0 for r in sisters),
        },
        "market_orders_vs_expected_by_week": market,
    }


def build_packs() -> dict:
    cfg = load_config()
    seeds = cfg["generator"]["heldout_seeds"]
    end = _d(read_truth(seeds[0])["as_of"])
    warehouse = repo_path(cfg["paths_tracker"]["warehouse"])
    rng = random.Random("marking-cutoffs")
    rng_main = random.Random("marking-cutoffs-main-2")
    used: set[str] = set()
    key, packs = {}, {}
    cons: dict[int, duckdb.DuckDBPyConnection] = {}
    for name, picked in choose(seeds).items():
        items = []
        for seed, s in picked:
            if seed not in cons:
                cons[seed] = duckdb.connect(str(warehouse / f"seed_{seed}.duckdb"), read_only=True)
            con = cons[seed]
            row = con.execute(
                "SELECT max(CASE WHEN milestone = 'go_live' THEN occurred_on END), "
                "max(CASE WHEN milestone = 'contract_signed' THEN occurred_on END) "
                "FROM stg_milestones WHERE site_id = ?",
                [s["site_id"]],
            ).fetchone()
            group_contract = con.execute(
                "SELECT group_contract_signed FROM stg_sites WHERE site_id = ?", [s["site_id"]]
            ).fetchone()[0]
            go_live = _d(row[0]) if row[0] else None
            contract = _d(row[1]) if row[1] else _d(group_contract)
            if name == "main":
                r, version = rng_main, MAIN_VERSION
            else:
                r, version = rng, 1
            cutoff = cutoff_for(r, s, go_live, contract, end, version)
            label = ""
            while not label or label in used:
                label = "".join(r.choice(LABEL_CHARS) for _ in range(3))
            used.add(label)
            items.append({"label": label} | timeline(con, s["site_id"], cutoff))
            key[label] = {
                "cutoff_version": version,
                "pack": name,
                "seed": seed,
                "site_id": s["site_id"],
                "cutoff": cutoff.isoformat(),
            }
        items.sort(key=lambda x: x["label"])
        packs[name] = items
    for con in cons.values():
        con.close()
    _MARKET.clear()
    out = repo_path(OUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    template = repo_path(TEMPLATE).read_text(encoding="utf-8")
    for name, items in packs.items():
        data = json.dumps({"pack": name, "timelines": items}, separators=(",", ":"))
        page = template.replace("/*PACK*/null", data)
        (out / f"{name}.html").write_text(page, encoding="utf-8", newline="\n")
    text = json.dumps(key, indent=1, sort_keys=True) + "\n"
    (out / "key.json").write_text(text, encoding="utf-8", newline="\n")
    return {name: len(items) for name, items in packs.items()}


# --- Scoring the owner's marks (rules in heldout/MARKING.md) ------------------------------------


def truly_at_risk(site: dict, cutoff: dt.date) -> bool:
    sc = load_config()["scoring"]
    if not site["stalls"]:
        return False
    stall = _d(site["stall_date"])
    lo = cutoff - dt.timedelta(days=sc["latest_useful_days"])
    hi = cutoff + dt.timedelta(days=sc["earliest_useful_days"])
    return lo <= stall <= hi


def _rates(says: list[bool], truth: list[bool]) -> dict:
    hit = sum(s and t for s, t in zip(says, truth, strict=True))
    marked, risky = sum(says), sum(truth)
    return {
        "marked_at_risk": marked,
        "correct_at_risk": hit,
        "recall": round(hit / risky, 4) if risky else None,
        "precision": round(hit / marked, 4) if marked else None,
        "accuracy": round(sum(s == t for s, t in zip(says, truth, strict=True)) / len(truth), 4),
    }


# Who made each pack's marks, as recorded in heldout/MARKING.md. The trial was marked by
# the owner; the main pack by an AI assistant from screenshots, reviewed by the owner.
MARKED_BY = {"trial": "owner", "main": "assistant"}


def score_marks(pack: str) -> dict:
    """Score `heldout/marking/marks_<pack>.json` and write `results/marking_<pack>.json`."""
    from rollout.evaluation.devruns import features_con, frozen_params
    from rollout.tracker.detect import run_detector

    cfg = load_config()
    marker = MARKED_BY[pack]
    folder = repo_path(OUT_DIR)
    marks = json.loads((folder / f"marks_{pack}.json").read_text(encoding="utf-8"))
    key = json.loads((folder / "key.json").read_text(encoding="utf-8"))
    runs = {"baseline": cfg["detector"]["baseline_run"], "detector": cfg["detector"]["frozen_run"]}
    truths: dict[int, dict] = {}
    flags: dict[tuple[str, int], set] = {}
    rows = []
    for m in marks["marks"]:
        k = key[m["label"]]
        if k["pack"] != pack:
            raise ValueError(f"{m['label']} belongs to the {k['pack']} pack")
        seed, sid, cutoff = k["seed"], k["site_id"], _d(k["cutoff"])
        if seed not in truths:
            truths[seed] = {s["site_id"]: s for s in read_truth(seed)["sites"]}
            for who, run_id in runs.items():
                con = features_con(seed)
                run_detector(con, frozen_params(run_id))
                flags[(who, seed)] = {
                    (r[0], _d(r[1]))
                    for r in con.execute("SELECT site_id, day FROM site_day_flags").fetchall()
                }
                con.close()
        site = truths[seed][sid]
        window = [cutoff - dt.timedelta(days=i) for i in range(DETECTOR_LOOKBACK_DAYS)]
        row = {
            "label": m["label"],
            "cutoff": cutoff.isoformat(),
            "truly_at_risk": truly_at_risk(site, cutoff),
            "scenario": site["scenario"],
            f"{marker}_at_risk": m.get("at_risk"),
            f"{marker}_confidence": m.get("confidence"),
        }
        for who in runs:
            row[f"{who}_at_risk"] = any((sid, d) in flags[(who, seed)] for d in window)
        rows.append(row)
    marked = [r for r in rows if r[f"{marker}_at_risk"] is not None]
    truth = [r["truly_at_risk"] for r in marked]
    out = {
        "pack": pack,
        "marked_by": marker,
        "timelines": len(rows),
        "marked": len(marked),
        "truly_at_risk": sum(truth),
        marker: _rates([r[f"{marker}_at_risk"] for r in marked], truth),
        "detector": _rates([r["detector_at_risk"] for r in marked], truth),
        "baseline": _rates([r["baseline_at_risk"] for r in marked], truth),
        f"{marker}_agrees_with_detector": sum(
            r[f"{marker}_at_risk"] == r["detector_at_risk"] for r in marked
        ),
        "rows": rows,
    }
    path = repo_path(f"results/marking_{pack}.json")
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out
