"""Builds one seed of synthetic rollout data: the world, the scenarios, the clean event stream,
the ground-truth labels, and finally the messy observed tables the tracker reads.

Everything is driven by random.Random instances seeded from strings, which Python hashes with
SHA-512, so the same seed gives the same data on every platform and Python version 3.12+.
Days are integer offsets from the configured start date (day 0 is a Monday).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from rollout.config import load_config, repo_path
from rollout.generator.label import Label, label_site
from rollout.groundtruth import write_truth

GENERATOR_VERSION = "1"

MILESTONES = [
    "contract_signed",
    "account_setup",
    "users_invited",
    "training_completed",
    "integration_connected",
    "go_live",
]
# Healthy gap, in days, from the previous milestone to this one.
GAPS = {
    "account_setup": (3, 8),
    "users_invited": (2, 6),
    "training_completed": (5, 12),
    "integration_connected": (4, 14),
    "go_live": (2, 6),
}
PLAN_DAYS = {"S": 30, "M": 35, "L": 42}  # contract to planned go-live
BASE_WEEKLY_ORDERS = {"S": 4, "M": 10, "L": 22}
USERS_PER_SITE = {"S": (3, 5), "M": (5, 9), "L": (8, 14)}
TICKET_SIZE_FACTOR = {"S": 1.0, "M": 1.3, "L": 1.7}

WEEKDAY_ORDERS = [1.0, 1.0, 1.0, 1.0, 1.0, 0.6, 0.1]
WEEKDAY_ORDER_NORM = sum(WEEKDAY_ORDERS) / 7
WEEKDAY_LOGINS = [1.0, 1.0, 1.0, 1.0, 1.0, 0.4, 0.05]

OWNERS = [("O1", "Asha"), ("O2", "Ben"), ("O3", "Chloe"), ("O4", "Dan"), ("O5", "Ella")]
GROUP_WORDS = [
    "Amberfield", "Brackenridge", "Copperleaf", "Dunmore", "Elmstead", "Fernhollow",
    "Greywater", "Hollinbrook", "Ivybank", "Juniper Row", "Kestrelmoor", "Larchmont",
    "Meadowsweet", "Nettlecombe", "Oakhaven", "Pebblecombe", "Quillstone", "Rowanmere",
    "Saltmarsh", "Thornmere", "Umberfold", "Valewick", "Willowbrook", "Yarrowdale",
    "Zephyr Lane", "Ashcombe", "Birchgate", "Cloverhill",
]  # fmt: skip
GROUP_SUFFIX = ["Group", "Holdings", "Co", "Collective"]

STALL_SCENARIOS = {
    "onboarding_drift": "Onboarding slowed down step by step, then stopped before go-live.",
    "integration_never": "Training finished but the integration was never connected.",
    "champion_leaves": "The site's most active user stopped logging in; ordering then faded.",
    "slow_fade": "Logins fell away over several weeks, and ordering followed.",
    "ticket_storm": "A burst of serious support tickets, then ordering stopped abruptly.",
    "group_quiet": "The whole customer group went quiet together after a billing dispute.",
}
FALSE_ALARM_SCENARIOS = {
    "planned_closure": "The site closed for two to three weeks, then reopened as normal.",
    "data_gap": "Orders and logins stopped arriving in the data for about ten days; the site "
    "kept trading.",
    "temporary_dip": "Ordering dipped for two to three weeks, then recovered.",
    "small_steady": "A small site that orders about once a week, below its contracted rate, "
    "steadily.",
    "slow_onboarding": "Onboarding took much longer than planned, but the site went live and is "
    "healthy.",
}
SCENARIO_COUNTS = {
    "onboarding_drift": 9,
    "integration_never": 7,
    "champion_leaves": 9,
    "slow_fade": 9,
    "ticket_storm": 6,
    "planned_closure": 12,
    "data_gap": 10,
    "temporary_dip": 12,
    "small_steady": 15,
    "slow_onboarding": 20,
}
ONBOARDING_SCENARIOS = ("onboarding_drift", "integration_never", "slow_onboarding")
LIVE_SCENARIOS = (
    "champion_leaves",
    "slow_fade",
    "ticket_storm",
    "planned_closure",
    "data_gap",
    "temporary_dip",
)


@dataclass
class User:
    uid: int
    role: str
    invited_on: int
    propensity: float
    never_logs_in: bool


@dataclass
class Site:
    idx: int
    group_id: str
    segment: str
    contract: int
    band: str = "S"
    owner_id: str = ""
    expected_weekly: int = 0
    true_weekly: float = 0.0
    planned: int = 0
    milestones: dict[str, int] = field(default_factory=dict)
    first_order_delay: int = 0
    scenario: str = "healthy"
    params: dict = field(default_factory=dict)
    users: list[User] = field(default_factory=list)
    # Clean stream
    orders: list[tuple[int, int, int, int]] = field(default_factory=list)  # day, sec, uid, lines
    logins: set[tuple[int, int]] = field(default_factory=set)  # (day, uid)
    tickets: list[dict] = field(default_factory=list)
    closed: set[int] = field(default_factory=set)
    gap_days: set[int] = field(default_factory=set)  # observed-data gap
    label: Label | None = None

    @property
    def go_live(self) -> int | None:
        return self.milestones.get("go_live")


def params() -> dict:
    return load_config()["generator"]["params"]


def rng_for(seed: int, *parts) -> random.Random:
    return random.Random(":".join(str(p) for p in (seed, *parts)))


def poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def ramp_down(d: int, start: int, length: int, floor: float) -> float:
    if d < start:
        return 1.0
    if d >= start + length:
        return floor
    return 1.0 - (1.0 - floor) * (d - start) / length


class Calendar:
    def __init__(self, start: date, days: int):
        self.start, self.days = start, days
        self.season = [self._season(start + timedelta(days=d)) for d in range(days)]

    @staticmethod
    def _season(day: date) -> float:
        if (day.month == 12 and day.day >= 22) or (day.month == 1 and day.day <= 2):
            return params()["season"]["christmas"]
        if day.month == 8:
            return params()["season"]["august"]
        if day.month == 4 and 7 <= day.day <= 20:
            return params()["season"]["april"]
        return 1.0

    def date(self, d: int) -> date:
        return self.start + timedelta(days=d)


# --- World: groups, sites, owners, schedules --------------------------------------------------


def build_world(seed: int, cal: Calendar) -> tuple[list[dict], list[Site]]:
    rng = rng_for(seed, "world")
    days = cal.days
    specs = (
        [("large", rng.randint(50, 95)) for _ in range(4)]
        + [("mid", rng.randint(6, 16)) for _ in range(6)]
        + [("independent", rng.randint(1, 3)) for _ in range(15)]
    )
    contract_days = [0] + [
        rng.randint(45, 280) if seg == "large" else rng.randint(30, 400) if seg == "mid" else 0
        for seg, _ in specs[1:]
    ]
    for i, (seg, _) in enumerate(specs):
        if seg == "independent":
            contract_days[i] = rng.randint(20, 480)
    order = [0] + sorted(range(1, len(specs)), key=lambda i: (contract_days[i], i))
    words = rng.sample(GROUP_WORDS, len(specs))

    groups, sites = [], []
    for rank, i in enumerate(order, start=1):
        seg, n = specs[i]
        gid = f"G{rank:02d}"
        g_contract = contract_days[i]
        groups.append(
            {
                "group_id": gid,
                "name": f"{words[rank - 1]} {rng.choice(GROUP_SUFFIX)}",
                "segment": "multi_site" if seg != "independent" else "independent",
                "contract_signed": cal.date(g_contract).isoformat(),
                "_seg": seg,
            }
        )
        if seg == "independent":
            site_days = [g_contract + k * rng.randint(10, 40) for k in range(n)]
        else:
            site_days, d = [], g_contract + 14
            if rank == 1:  # the pilot: one site first, the rest of the group months later
                site_days, d = [0], 110
            batch = (6, 12) if seg == "large" else (3, 6)
            while len(site_days) < n:
                size = min(rng.randint(*batch), n - len(site_days))
                site_days += [d] * size
                d += rng.randint(21, 35)
        for sd in site_days:
            if sd <= days - 15:
                sites.append(Site(idx=0, group_id=gid, segment=seg, contract=sd))

    sites.sort(key=lambda s: (s.contract, s.group_id))
    for n, s in enumerate(sites, start=1):
        s.idx = n
    assign_owners(rng, groups, sites)
    for s in sites:
        srng = rng_for(seed, "site", s.idx)
        weights = {"large": (0, 0.6, 0.4), "mid": (0.4, 0.5, 0.1), "independent": (0.6, 0.4, 0)}
        s.band = srng.choices("SML", weights=weights[s.segment])[0]
        s.expected_weekly = max(1, round(BASE_WEEKLY_ORDERS[s.band] * srng.uniform(0.8, 1.25)))
        s.true_weekly = s.expected_weekly * srng.uniform(*params()["true_rate_range"])
        s.planned = s.contract + PLAN_DAYS[s.band]
        s.milestones = healthy_schedule(srng, s.contract)
        s.first_order_delay = srng.randint(1, 6)
        s.users = make_users(srng, s)
    for g in groups:
        del g["_seg"]
    return groups, sites


def assign_owners(rng: random.Random, groups: list[dict], sites: list[Site]) -> None:
    load = Counter()
    by_group: dict[str, list[Site]] = {}
    for s in sites:
        by_group.setdefault(s.group_id, []).append(s)
    large = [g["group_id"] for g in groups if g["_seg"] == "large"]
    owners = [o for o, _ in OWNERS[:4]]
    rng.shuffle(owners)
    for gid, oid in zip(large, owners, strict=True):
        for s in by_group.get(gid, []):
            s.owner_id = oid
        load[oid] += len(by_group.get(gid, []))
    for g in groups:
        if g["group_id"] in large:
            continue
        oid = min((o for o, _ in OWNERS), key=lambda o: (load[o], o))
        for s in by_group.get(g["group_id"], []):
            s.owner_id = oid
        load[oid] += len(by_group.get(g["group_id"], []))


def healthy_schedule(rng: random.Random, contract: int, stretch: float = 1.0, cap: int = 99):
    out, d = {"contract_signed": contract}, contract
    for name in MILESTONES[1:]:
        lo, hi = GAPS[name]
        d += min(cap, round(rng.randint(lo, hi) * stretch))
        out[name] = d
    return out


def make_users(rng: random.Random, s: Site) -> list[User]:
    invited = s.milestones["users_invited"]
    users = []
    for k in range(rng.randint(*USERS_PER_SITE[s.band])):
        champion = k == 0
        late = not champion and rng.random() < 0.2
        users.append(
            User(
                uid=k,
                role="admin" if champion else "staff",
                invited_on=invited + (rng.randint(5, 60) if late else 0),
                propensity=rng.uniform(0.75, 0.92) if champion else rng.uniform(0.2, 0.6),
                never_logs_in=not champion and rng.random() < 0.12,
            )
        )
    return users


# --- Scenarios -------------------------------------------------------------------------------


def assign_scenarios(seed: int, sites: list[Site], days: int) -> None:
    rng = rng_for(seed, "scenarios")
    free = {s.idx: s for s in sites if s.idx != 1}  # the pilot site stays healthy

    # One mid-size group goes quiet together.
    by_group: dict[str, list[Site]] = {}
    for s in sites:
        by_group.setdefault(s.group_id, []).append(s)
    candidates = [
        gid
        for gid, ss in sorted(by_group.items())
        if ss[0].segment == "mid" and sum(s.go_live <= days - 150 for s in ss) >= 5
    ]
    if candidates:
        gid = rng.choice(candidates)
        live = [s for s in by_group[gid] if s.go_live <= days - 150]
        start = min(max(s.go_live for s in live) + 30, days - 90)
        for s in live:
            s.scenario = "group_quiet"
            s.params = {"start": start + rng.randint(0, 10)}
            free.pop(s.idx, None)

    def pick(name: str, eligible) -> None:
        pool = [s for s in free.values() if eligible(s)]
        for s in rng.sample(pool, min(SCENARIO_COUNTS[name], len(pool))):
            s.scenario = name
            free.pop(s.idx)

    for name in ONBOARDING_SCENARIOS:
        pick(name, lambda s: s.contract <= days - 150)
    for name in LIVE_SCENARIOS:
        pick(name, lambda s: s.go_live <= days - 130)
    pick("small_steady", lambda s: s.band == "S" and s.contract <= days - 100)

    for s in sites:
        apply_scenario(rng_for(seed, "scenario", s.idx), s, days)


def apply_scenario(rng: random.Random, s: Site, days: int) -> None:
    sc, go_live = s.scenario, s.go_live
    if sc == "slow_onboarding":
        s.milestones = healthy_schedule(rng, s.contract, stretch=rng.uniform(1.6, 2.2), cap=24)
    elif sc == "onboarding_drift":
        stop = rng.choice(["account_setup", "users_invited", "training_completed"])
        d, kept = s.contract, {"contract_signed": s.contract}
        for k, name in enumerate(MILESTONES[1:], start=1):
            lo, hi = GAPS[name]
            d += round(rng.randint(lo, hi) * (1 + params()["drift_gap_growth"]) ** k)
            kept[name] = d
            if name == stop:
                break
        s.milestones = kept
        s.params = {"stopped_after": stop}
    elif sc == "integration_never":
        s.milestones = {
            k: v for k, v in s.milestones.items() if k not in ("integration_connected", "go_live")
        }
        s.params = {"stopped_after": "training_completed"}
    elif sc in LIVE_SCENARIOS:
        latest = min(go_live + 200, days - 100)
        start = rng.randint(go_live + 40, max(go_live + 40, latest))
        s.params = {"start": start}
        if sc == "planned_closure":
            length = rng.randint(14, 24)
            s.params |= {"days": length, "notice_ticket": rng.random() < 0.5}
            s.closed = set(range(start, start + length))
        elif sc == "data_gap":
            length = rng.randint(9, 14)
            s.params |= {"days": length, "integration_ticket": rng.random() < 0.5}
            s.gap_days = set(range(start, start + length))
        elif sc == "temporary_dip":
            s.params |= {"days": rng.randint(14, 21)}
    elif sc == "small_steady":
        s.expected_weekly = 2
        s.params = {"weekday": rng.randint(0, 4)}
    # Users are rebuilt if the invite date moved.
    if "users_invited" in s.milestones and s.milestones["users_invited"] != (
        s.users[0].invited_on if s.users else None
    ):
        shift = s.milestones["users_invited"] - s.users[0].invited_on
        for u in s.users:
            u.invited_on += shift
    if "users_invited" not in s.milestones:
        s.users = []


def health(s: Site, d: int) -> tuple[float, float]:
    """(orders multiplier, logins multiplier) for the site's scenario on day d."""
    p, sc = s.params, s.scenario
    if d in s.closed:
        return 0.0, 0.0
    if sc.startswith("ho_"):
        from rollout.generator import heldout

        return heldout.health(s, d)
    if sc == "champion_leaves":
        return ramp_down(d, p["start"] + 7, 28, params()["champion_order_floor"]), ramp_down(
            d, p["start"] + 14, 26, 0.3
        )
    if sc == "slow_fade":
        return (
            ramp_down(d, p["start"] + 14, 49, params()["fade_order_floor"]),
            ramp_down(d, p["start"], 49, params()["fade_login_floor"]),
        )
    if sc == "ticket_storm":
        orders = 0.05 if d >= p["start"] + 18 else 1.0
        return orders, ramp_down(d, p["start"] + 10, 14, 0.25)
    if sc == "group_quiet":
        return ramp_down(d, p["start"] + 10, 35, 0.1), ramp_down(d, p["start"], 35, 0.2)
    if sc == "temporary_dip" and p["start"] <= d < p["start"] + p["days"]:
        return params()["dip_order_level"], 0.5
    return 1.0, 1.0


# --- Clean event stream ------------------------------------------------------------------------


def simulate(seed: int, s: Site, cal: Calendar) -> None:
    rng = rng_for(seed, "simulate", s.idx)
    days, go_live = cal.days, s.go_live
    training = s.milestones.get("training_completed")
    stop_day = max(s.milestones.values()) if s.scenario in ("onboarding_drift",) else None
    if s.scenario == "ho_integration_stuck":
        stop_day = s.milestones["users_invited"]  # invited users try it, then fade
    heldout = None
    if s.scenario.startswith("ho_"):
        from rollout.generator import heldout
    first_order = go_live + s.first_order_delay if go_live is not None else None
    start = s.users[0].invited_on if s.users else days
    for d in range(min(start, days), days):
        wd = d % 7
        order_h, login_h = health(s, d)
        live = go_live is not None and d >= go_live
        today: list[int] = []
        for u in s.users:
            if u.never_logs_in or u.invited_on > d:
                continue
            if live:
                prob = u.propensity * WEEKDAY_LOGINS[wd] * math.sqrt(cal.season[d]) * login_h
                if s.scenario == "champion_leaves" and u.role == "admin" and d >= s.params["start"]:
                    prob = 0.0
                if heldout is not None:
                    prob = heldout.login_prob(s, u, d, prob)
            elif training is not None and d >= training - 3:
                # Trained users try the platform; without go-live, interest fades.
                prob = u.propensity * (0.3 if d <= training + 21 else 0.05) * WEEKDAY_LOGINS[wd]
            elif stop_day is not None and d <= stop_day + 14:
                prob = u.propensity * 0.1 * WEEKDAY_LOGINS[wd]
            else:
                prob = 0.0
            if rng.random() < prob:
                today.append(u.uid)
        n = 0
        if live and d >= first_order:
            ramp = min(1.0, 0.3 + 0.7 * (d - first_order) / 35)
            if s.scenario == "small_steady":
                n = int(wd == s.params["weekday"] and rng.random() < 0.92 * cal.season[d])
                n += int(rng.random() < 0.03 * order_h)
            else:
                mean = s.true_weekly / 7 / WEEKDAY_ORDER_NORM * WEEKDAY_ORDERS[wd]
                n = poisson(rng, mean * cal.season[d] * ramp * order_h)
        for _ in range(n):
            if not today:
                active = [u for u in s.users if u.invited_on <= d and not u.never_logs_in]
                champion_gone = (
                    s.scenario in ("champion_leaves", "ho_champion_leaves")
                    and d >= s.params["start"]
                )
                active = [u for u in active if not (champion_gone and u.role == "admin")] or active
                if not active:
                    break
                today.append(rng.choice(active).uid)
            sec = rng.randint(7 * 3600, 19 * 3600)
            uid = rng.choice(today) if heldout is None else heldout.order_user(rng, s, d, today)
            s.orders.append((d, sec, uid, 1 + poisson(rng, 4)))
        s.logins.update((d, uid) for uid in today)
        simulate_tickets(rng, s, d, live, wd)
    scenario_tickets(rng, s, days)


TICKET_CATEGORIES = (["how_to", "bug", "billing", "integration"], [0.4, 0.25, 0.15, 0.2])
SEVERITY = (["low", "medium", "high"], [0.6, 0.3, 0.1])
RESOLVE_DAYS = {"low": (1, 5), "medium": (2, 10), "high": (3, 15)}


def add_ticket(rng, s: Site, day: int, category: str, severity: str, resolve: int | None):
    s.tickets.append(
        {
            "opened": day,
            "sec": rng.randint(8 * 3600, 18 * 3600),
            "closed": None if resolve is None else day + resolve,
            "category": category,
            "severity": severity,
        }
    )


def simulate_tickets(rng, s: Site, d: int, live: bool, wd: int) -> None:
    if wd >= 5 or d in s.closed:
        return
    if s.scenario.startswith("ho_"):
        from rollout.generator import heldout

        if heldout.quiet_tickets(s, d):
            return
    if live:
        rate = 0.035 * TICKET_SIZE_FACTOR[s.band]
    elif d >= s.contract and s.scenario != "onboarding_drift":
        rate = 0.03
    else:
        return
    if rng.random() < rate:
        cat = rng.choices(*TICKET_CATEGORIES)[0]
        sev = rng.choices(*SEVERITY)[0]
        add_ticket(rng, s, d, cat, sev, rng.randint(*RESOLVE_DAYS[sev]))


def scenario_tickets(rng, s: Site, days: int) -> None:
    p, sc = s.params, s.scenario
    if sc.startswith("ho_"):
        from rollout.generator import heldout

        heldout.tickets(rng, s, days)
    elif sc == "integration_never":
        d = s.milestones["training_completed"] + 5
        while d < min(days, s.milestones["training_completed"] + 70):
            sev = rng.choice(["medium", "high"])
            add_ticket(
                rng, s, d, "integration", sev, None if rng.random() < 0.3 else rng.randint(15, 40)
            )
            d += rng.randint(6, 12)
    elif sc == "ticket_storm":
        for _ in range(rng.randint(4, 8)):
            day = p["start"] + rng.randint(0, 14)
            add_ticket(
                rng, s, day, "bug", "high", None if rng.random() < 0.3 else rng.randint(25, 50)
            )
    elif sc == "group_quiet":
        add_ticket(rng, s, p["start"], "billing", "medium", rng.randint(20, 40))
    elif sc == "planned_closure" and p["notice_ticket"]:
        add_ticket(rng, s, p["start"] - rng.randint(2, 7), "notice", "low", 1)
    elif sc == "data_gap" and p["integration_ticket"]:
        add_ticket(rng, s, p["start"] + rng.randint(2, 5), "integration", "medium", p["days"] + 1)
    s.tickets = [t for t in s.tickets if t["opened"] < days]


def apply_label(s: Site, days: int) -> None:
    counts = [0] * days
    for d, *_ in s.orders:
        counts[d] += 1
    pre_live = [v for k, v in s.milestones.items() if k != "go_live" and v < days]
    go_live = s.go_live if s.go_live is not None and s.go_live < days else None
    s.label = label_site(pre_live, go_live, s.planned, counts, s.expected_weekly, s.closed, days)


# --- Observed tables (with mess) ---------------------------------------------------------------


def ts(cal: Calendar, d: int, sec: int) -> str:
    return (datetime.combine(cal.date(d), datetime.min.time()) + timedelta(seconds=sec)).isoformat(
        sep=" "
    )


def observe(seed: int, sites: list[Site], cal: Calendar) -> tuple[dict[str, list[dict]], Counter]:
    rng = rng_for(seed, "mess")
    mess_p = params()["mess"]
    mess = Counter()
    tables: dict[str, list[dict]] = {
        k: [] for k in ("users", "milestones", "logins", "orders", "tickets")
    }
    order_rows, ticket_rows, milestone_rows = [], [], []
    uid_base = 0
    for s in sites:
        sid = f"S{s.idx:04d}"
        uid_map = {u.uid: f"U{uid_base + u.uid + 1:05d}" for u in s.users}
        uid_base += len(s.users)
        for u in s.users:
            if u.invited_on < cal.days:
                tables["users"].append(
                    {
                        "user_id": uid_map[u.uid],
                        "site_id": sid,
                        "invited_on": cal.date(u.invited_on).isoformat(),
                        "role": u.role,
                    }
                )
        for name in MILESTONES:
            if name not in s.milestones or s.milestones[name] >= cal.days:
                continue
            day = s.milestones[name]
            drop = (
                0.0
                if name == "contract_signed"
                else mess_p["go_live_missing"]
                if name == "go_live"
                else mess_p["milestone_missing"]
            )
            if rng.random() < drop:
                mess["milestone_missing"] += 1
                continue
            r = rng.random()
            on_time = 1 - mess_p["milestone_lag_share"] - mess_p["milestone_late_share"]
            lag = (
                0
                if r < on_time
                else rng.randint(1, 3)
                if r < 1 - mess_p["milestone_late_share"]
                else rng.randint(4, 12)
            )
            mess["milestone_recorded_late"] += lag > 3
            copies = [lag] + (
                [lag + rng.randint(1, 5)] if rng.random() < mess_p["milestone_duplicate"] else []
            )
            mess["milestone_duplicate"] += len(copies) - 1
            for c in copies:
                if day + c < cal.days:
                    milestone_rows.append(
                        (day + c, rng.randint(9 * 3600, 18 * 3600), sid, name, day)
                    )
        for d, uid in sorted(s.logins):
            if d in s.gap_days:
                continue
            tables["logins"].append(
                {"user_id": uid_map[uid], "site_id": sid, "day": cal.date(d).isoformat()}
            )
        for d, sec, uid, lines in s.orders:
            if d in s.gap_days:
                mess["order_hidden_by_gap"] += 1
                continue
            row = (d, sec, sid, uid_map[uid], lines)
            order_rows.append(row)
            if rng.random() < mess_p["order_duplicate"]:
                order_rows.append(row + ("dup",))
                mess["order_duplicate"] += 1
        for t in s.tickets:
            ticket_rows.append((t["opened"], t["sec"], sid, t))
    for n, (rd, sec, sid, name, day) in enumerate(
        sorted(milestone_rows, key=lambda r: r[:4]), start=1
    ):
        tables["milestones"].append(
            {
                "event_id": f"E{n:06d}",
                "site_id": sid,
                "milestone": name,
                "occurred_on": cal.date(day).isoformat(),
                "recorded_at": ts(cal, rd, sec),
            }
        )
    order_rows.sort(key=lambda r: (r[0], r[1], r[2], len(r)))
    n = 0
    for r in order_rows:
        if len(r) == 5:
            n += 1
        tables["orders"].append(
            {
                "order_id": f"O{n:07d}",
                "site_id": r[2],
                "user_id": r[3],
                "placed_at": ts(cal, r[0], r[1]),
                "lines": r[4],
            }
        )
    for n, (d, sec, sid, t) in enumerate(
        sorted(ticket_rows, key=lambda r: (r[0], r[1], r[2])), start=1
    ):
        closed = t["closed"]
        tables["tickets"].append(
            {
                "ticket_id": f"T{n:05d}",
                "site_id": sid,
                "opened_at": ts(cal, d, sec),
                "closed_at": ts(cal, closed, sec)
                if closed is not None and closed < cal.days
                else "",
                "category": t["category"],
                "severity": t["severity"],
            }
        )
    tables["logins"].sort(key=lambda r: (r["day"], r["site_id"], r["user_id"]))
    return tables, mess


# --- Entry point -------------------------------------------------------------------------------


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> str:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


COLUMNS = {
    "groups": ["group_id", "name", "segment", "contract_signed"],
    "owners": ["owner_id", "name"],
    "sites": [
        "site_id",
        "group_id",
        "owner_id",
        "size_band",
        "expected_weekly_orders",
        "planned_go_live",
    ],
    "users": ["user_id", "site_id", "invited_on", "role"],
    "milestones": ["event_id", "site_id", "milestone", "occurred_on", "recorded_at"],
    "logins": ["user_id", "site_id", "day"],
    "orders": ["order_id", "site_id", "user_id", "placed_at", "lines"],
    "tickets": ["ticket_id", "site_id", "opened_at", "closed_at", "category", "severity"],
}


def generate(
    seed: int,
    raw_root: Path | None = None,
    truth_root: Path | None = None,
    scenario_set: str = "dev",
) -> dict:
    """Write one seed's raw tables and ground truth. Returns a summary for docs/DATA.md.

    scenario_set "dev" plants the development scenarios; "heldout" plants only the owner's
    held-out stories (rollout.generator.heldout).
    """
    if scenario_set not in ("dev", "heldout"):
        raise ValueError(f"unknown scenario set {scenario_set!r}")
    cfg = load_config()
    gen = cfg["generator"]
    start = gen["start_date"]
    start = start if isinstance(start, date) else date.fromisoformat(start)
    cal = Calendar(start, gen["days"])
    raw_root = raw_root if raw_root is not None else repo_path(cfg["paths_data"]["raw"])

    groups, sites = build_world(seed, cal)
    if scenario_set == "heldout":
        from rollout.generator import heldout

        heldout.assign(seed, sites, cal.days)
    else:
        assign_scenarios(seed, sites, cal.days)
    for s in sites:
        simulate(seed, s, cal)
        apply_label(s, cal.days)
    tables, mess = observe(seed, sites, cal)
    tables["groups"] = groups
    tables["owners"] = [{"owner_id": o, "name": n} for o, n in OWNERS]
    tables["sites"] = [
        {
            "site_id": f"S{s.idx:04d}",
            "group_id": s.group_id,
            "owner_id": s.owner_id,
            "size_band": s.band,
            "expected_weekly_orders": s.expected_weekly,
            "planned_go_live": cal.date(s.planned).isoformat(),
        }
        for s in sites
    ]

    out = raw_root / f"seed_{seed}"
    out.mkdir(parents=True, exist_ok=True)
    hashes = {
        name: write_csv(out / f"{name}.csv", tables[name], cols) for name, cols in COLUMNS.items()
    }
    manifest = {
        "seed": seed,
        "generator_version": GENERATOR_VERSION,
        "start_date": cal.start.isoformat(),
        "end_date": cal.date(cal.days - 1).isoformat(),
        "rows": {name: len(tables[name]) for name in COLUMNS},
        "sha256": hashes,
    }
    text = json.dumps(manifest, indent=1) + "\n"
    (out / "manifest.json").write_text(text, encoding="utf-8", newline="\n")

    truth = {
        "seed": seed,
        **({"scenario_set": "heldout"} if scenario_set == "heldout" else {}),
        "as_of": cal.date(cal.days - 1).isoformat(),
        "sites": [truth_record(s, cal) for s in sites],
    }
    write_truth(seed, truth, truth_root)
    return summarise(seed, sites, manifest, mess)


def truth_record(s: Site, cal: Calendar) -> dict:
    lab = s.label
    reasons = STALL_SCENARIOS | FALSE_ALARM_SCENARIOS
    params = {
        k: (cal.date(v).isoformat() if k in ("start", "retrained_day") else v)
        for k, v in s.params.items()
    }
    return {
        "site_id": f"S{s.idx:04d}",
        "scenario": s.scenario,
        "scenario_is_stall": planned_stall(s),
        "scenario_reason": _heldout_reason(s) or reasons.get(s.scenario, "Healthy rollout."),
        "params": params,
        "stalls": lab.stalls,
        "stall_kind": lab.kind,
        "stall_date": cal.date(lab.stall_day).isoformat() if lab.stall_day is not None else None,
    }


def planned_stall(s: Site) -> bool:
    if s.scenario.startswith("ho_"):
        from rollout.generator import heldout

        return heldout.is_planned_stall(s)
    return s.scenario in STALL_SCENARIOS


def _heldout_reason(s: Site) -> str | None:
    if not s.scenario.startswith("ho_"):
        return None
    from rollout.generator import heldout

    return heldout.reason(s)


def summarise(seed: int, sites: list[Site], manifest: dict, mess: Counter) -> dict:
    days = load_config()["generator"]["days"]
    by_scenario: dict[str, Counter] = {}
    for s in sites:
        key = {True: "stalled", False: "not_stalled", None: "undecided"}[s.label.stalls]
        by_scenario.setdefault(s.scenario, Counter())[key] += 1
    stalled = [s for s in sites if s.label.stalls]
    intended = [s for s in sites if planned_stall(s)]
    return {
        "seed": seed,
        "groups": len({s.group_id for s in sites}),
        "sites": len(sites),
        "live_at_end": sum(s.go_live is not None and s.go_live < days for s in sites),
        "stalled": len(stalled),
        "stalled_onboarding": sum(s.label.kind == "onboarding" for s in stalled),
        "stalled_live": sum(s.label.kind == "live" for s in stalled),
        "undecided": sum(s.label.stalls is None for s in sites),
        "stall_scenarios": len(intended),
        "stall_scenarios_meeting_definition": sum(bool(s.label.stalls) for s in intended),
        "unplanned_stalls": sum(not planned_stall(s) for s in stalled),
        # Sites live at the end of every 3rd month (day 0 is month 0): the "one site to
        # hundreds" growth curve.
        "live_by_quarter": [
            sum(s.go_live is not None and s.go_live <= d for s in sites)
            for d in range(90, days, 91)
        ],
        "by_scenario": {k: dict(v) for k, v in sorted(by_scenario.items())},
        "rows": manifest["rows"],
        "mess": dict(sorted(mess.items())),
    }
