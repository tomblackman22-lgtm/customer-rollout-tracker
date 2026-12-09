"""Held-out scenarios: the owner's eight stories (heldout/STORIES.md), as Claude read them
in heldout/READING.md before any held-out data existed.

These are only ever planted on the held-out seeds. Every other site on those seeds is
healthy; none of the development scenarios appear. The hooks in build.py only fire for
scenario names starting with "ho_", so the development data is unchanged byte for byte.
"""

from __future__ import annotations

import random

from rollout.generator import build as b

STALLS = {
    "ho_champion_leaves": "Story 1: the lead user left and ordering fell to an occasional order.",
    "ho_integration_stuck": "Story 2: the integration was never connected; onboarding stalled.",
    "ho_site_resists": "Story 3: head office signed but the site's manager kept ordering "
    "elsewhere.",
    "ho_bad_start": "Story 4: early orders went wrong, a burst of tickets, then the site "
    "drifted away.",
    "ho_new_owner": "Story 5: the site changed owner and stopped overnight.",
}
FALSE_ALARMS = {
    "ho_refit": "Story 6: the site closed or ran at reduced capacity for a refit, then recovered.",
    "ho_shared_login": "Story 7: the whole team shares one login; ordering is normal.",
    "ho_noisy_starter": "Story 8: a large site with lots of early questions that became a "
    "strong site.",
}
TAKEOVER_REASON = (
    "Story 1, takeover: the lead user left but another user took over the ordering at once."
)
# Common = 10 sites per seed, occasional = 6, rare = 3 (heldout/READING.md).
COUNTS = {
    "ho_champion_leaves": 10,
    "ho_integration_stuck": 10,
    "ho_site_resists": 6,
    "ho_bad_start": 6,
    "ho_new_owner": 3,
    "ho_refit": 6,
    "ho_shared_login": 10,
    "ho_noisy_starter": 6,
}


def is_heldout(s) -> bool:
    return s.scenario.startswith("ho_")


def is_planned_stall(s) -> bool:
    """A planted stall. The Story 1 takeover variant is planted as a non-stall."""
    if s.scenario == "ho_champion_leaves":
        return s.params.get("variant") != "takeover"
    return s.scenario in STALLS


def reason(s) -> str:
    if s.scenario == "ho_champion_leaves" and s.params.get("variant") == "takeover":
        return TAKEOVER_REASON
    return (STALLS | FALSE_ALARMS)[s.scenario]


# --- Assignment --------------------------------------------------------------------------------


def assign(seed: int, sites: list, days: int) -> None:
    rng = b.rng_for(seed, "heldout-scenarios")
    free = {s.idx: s for s in sites if s.idx != 1}  # the pilot site stays healthy

    def pick(name: str, eligible) -> None:
        pool = [s for s in free.values() if eligible(s)]
        for s in rng.sample(pool, min(COUNTS[name], len(pool))):
            s.scenario = name
            free.pop(s.idx)

    # Most constrained first, so each story finds the sites it describes.
    pick("ho_new_owner", lambda s: s.segment in ("independent", "mid") and s.go_live <= days - 250)
    pick("ho_integration_stuck", lambda s: s.segment == "independent" and s.contract <= days - 150)
    pick("ho_site_resists", lambda s: s.segment in ("mid", "large") and s.go_live <= days - 130)
    pick("ho_noisy_starter", lambda s: s.band == "L" and s.go_live <= days - 100)
    pick("ho_champion_leaves", lambda s: s.band == "S" and s.go_live <= days - 130)
    pick("ho_shared_login", lambda s: s.band == "S" and s.contract <= days - 100)
    pick("ho_bad_start", lambda s: s.go_live <= days - 100)
    pick("ho_refit", lambda s: s.go_live <= days - 130)
    for s in sites:
        if is_heldout(s):
            apply(b.rng_for(seed, "scenario", s.idx), s, days)


def apply(rng: random.Random, s, days: int) -> None:
    sc, go = s.scenario, s.go_live
    if sc == "ho_champion_leaves":
        start = rng.randint(go + 60, max(go + 60, min(go + 240, days - 70)))
        r = rng.random()
        variant = "takeover" if r < 1 / 3 else "retrained" if rng.random() < 0.25 else "dormant"
        s.params = {"start": start, "variant": variant, "floor": rng.uniform(0.05, 0.10)}
        if variant == "retrained":
            s.params["retrained_day"] = start + rng.randint(42, 70)
        for u in s.users[1:]:
            u.propensity *= 0.4  # invited but never really trained
    elif sc == "ho_integration_stuck":
        kept = {k: s.milestones[k] for k in ("contract_signed", "account_setup", "users_invited")}
        late = rng.random() < 0.5
        s.params = {"late_go_live": late, "level": rng.uniform(0.6, 0.9)}
        if late:
            integ = s.planned + rng.randint(75, 120)
            train = integ + rng.randint(1, 4)
            kept |= {
                "integration_connected": integ,
                "training_completed": train,
                "go_live": train + rng.randint(1, 3),
            }
        s.milestones = kept
    elif sc == "ho_site_resists":
        s.params = {"fall_days": rng.randint(14, 28), "floor": rng.uniform(0.10, 0.20)}
    elif sc == "ho_bad_start":
        s.params = {"tickets": rng.randint(3, 6)}
    elif sc == "ho_new_owner":
        s.params = {"start": rng.randint(go + 180, days - 60)}
    elif sc == "ho_refit":
        start = rng.randint(go + 40, max(go + 40, min(go + 300, days - 60)))
        if rng.random() < 0.25:
            length = rng.randint(6, 8)
            s.params = {"start": start, "kind": "closed", "days": length}
            s.closed = set(range(start, start + length))
        else:
            s.params = {
                "start": start,
                "kind": "reduced",
                "days": rng.randint(14, 21),
                "level": rng.uniform(0.2, 0.5),
            }
    elif sc == "ho_shared_login":
        for u in s.users[1:]:
            u.never_logs_in = True
        if s.users:
            s.users[0].propensity = rng.uniform(0.92, 0.98)
    elif sc == "ho_noisy_starter":
        s.params = {
            "early": rng.uniform(0.4, 0.6),
            "after": rng.uniform(1.0, 1.2),
            "tickets": rng.randint(10, 20),
        }


# --- Behaviour ---------------------------------------------------------------------------------


def health(s, d: int) -> tuple[float, float]:
    """(orders multiplier, logins multiplier) on day d."""
    p, sc, go = s.params, s.scenario, s.go_live
    if sc == "ho_champion_leaves":
        if p["variant"] == "takeover":
            return 1.0, 1.0
        orders = b.ramp_down(d, p["start"] + 3, 10, p["floor"])
        back = p.get("retrained_day")
        if back is not None and d >= back:
            orders = min(0.7, p["floor"] + (0.7 - p["floor"]) * (d - back) / 14)
        return orders, 1.0
    if sc == "ho_integration_stuck":
        return (p["level"], 1.0) if p["late_go_live"] else (1.0, 1.0)
    if sc == "ho_site_resists":
        if d < go + 7:
            return 1.0, 1.0
        return b.ramp_down(d, go + 7, p["fall_days"], p["floor"]), 1.0
    if sc == "ho_bad_start":
        return b.ramp_down(d, go + 7, 23, 0.05), b.ramp_down(d, go + 10, 25, 0.1)
    if sc == "ho_new_owner":
        return (0.0, 0.0) if d >= p["start"] else (1.0, 1.0)
    if sc == "ho_refit" and p["kind"] == "reduced" and p["start"] <= d < p["start"] + p["days"]:
        return p["level"], p["level"]
    if sc == "ho_noisy_starter":
        return (p["early"], 1.0) if d < go + 14 else (p["after"], 1.0)
    return 1.0, 1.0


def login_prob(s, u, d: int, prob: float) -> float:
    """Adjust a live user's login chance for the story."""
    p = s.params
    if s.scenario == "ho_champion_leaves" and d >= p["start"]:
        if u.role == "admin":
            return 0.0
        if p["variant"] == "takeover" and u.uid == 1:
            return 0.85 * b.WEEKDAY_LOGINS[d % 7]
        if p["variant"] == "retrained" and u.uid == 1 and d >= p["retrained_day"]:
            return 0.8 * b.WEEKDAY_LOGINS[d % 7]
    return prob


def order_user(rng: random.Random, s, d: int, today: list[int]) -> int:
    """Who places an order. Story 1: the lead user places nearly all of them."""
    if s.scenario == "ho_champion_leaves":
        p = s.params
        lead = 0 if d < p["start"] else 1 if p["variant"] != "dormant" else None
        if lead is not None and rng.random() < 0.9 and any(u.uid == lead for u in s.users):
            if lead not in today:
                today.append(lead)
            return lead
    return rng.choice(today)


def quiet_tickets(s, d: int) -> bool:
    """Days on which the site raises no ordinary tickets."""
    if s.scenario == "ho_bad_start":
        return d >= s.go_live + 14  # "then stop raising them"
    if s.scenario == "ho_new_owner":
        return d >= s.params["start"]  # "no complaint and no ticket"
    return False


def tickets(rng: random.Random, s, days: int) -> None:
    p, sc, go = s.params, s.scenario, s.go_live
    if sc == "ho_integration_stuck":
        opened = s.milestones["users_invited"] + rng.randint(3, 10)
        integ = s.milestones.get("integration_connected")
        b.add_ticket(
            rng, s, opened, "integration", "medium", None if integ is None else integ - opened
        )
    elif sc == "ho_bad_start":
        for _ in range(p["tickets"]):
            day = go + rng.randint(0, 13)
            cat = "bug" if rng.random() < 0.8 else "how_to"
            sev = "high" if rng.random() < 0.5 else "medium"
            b.add_ticket(rng, s, day, cat, sev, None if rng.random() < 0.3 else rng.randint(5, 20))
    elif sc == "ho_noisy_starter":
        for _ in range(p["tickets"]):
            day = go + rng.randint(0, 20)
            cat = rng.choices(["how_to", "bug", "billing"], [0.65, 0.3, 0.05])[0]
            sev = rng.choices(["low", "medium", "high"], [0.55, 0.4, 0.05])[0]
            b.add_ticket(rng, s, day, cat, sev, rng.randint(1, 7))
