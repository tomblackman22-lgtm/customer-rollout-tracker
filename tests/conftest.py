"""Shared fixtures. The hand-worked example for the metric tests lives here."""

from __future__ import annotations

import csv
import datetime as dt

import pytest

from rollout.tracker.load import TABLES, load_raw
from rollout.tracker.models import build_models

AS_OF = dt.date(2025, 3, 2)

RAW = {  # the hand-worked example: see tests/test_models.py for the expected values
    "groups": [
        ("G01", "Testgroup One", "multi_site", "2025-01-06"),
        ("G02", "Testgroup Two", "multi_site", "2025-01-06"),
    ],
    "owners": [("O1", "Asha")],
    "sites": [
        ("S0001", "G01", "O1", "M", 10, "2025-01-20"),
        ("S0002", "G02", "O1", "S", 4, "2025-02-10"),
        ("S0003", "G02", "O1", "L", 20, "2025-02-24"),
        ("S0004", "G01", "O1", "S", 4, "2025-02-03"),
    ],
    "users": [
        ("U1", "S0001", "2025-01-10", "admin"),
        ("U2", "S0001", "2025-01-10", "staff"),
        ("U3", "S0001", "2025-01-10", "staff"),
        ("U4", "S0001", "2025-01-10", "staff"),
        ("U5", "S0002", "2025-01-20", "admin"),
        ("U6", "S0002", "2025-01-20", "staff"),
        ("U7", "S0004", "2025-01-20", "admin"),
        ("U8", "S0004", "2025-01-20", "staff"),
    ],
    "milestones": [
        ("E1", "S0001", "contract_signed", "2025-01-06", "2025-01-06 10:00:00"),
        ("E2", "S0001", "go_live", "2025-01-20", "2025-01-20 12:00:00"),
        ("E3", "S0001", "go_live", "2025-01-20", "2025-01-23 09:00:00"),  # duplicate
        ("E4", "S0002", "contract_signed", "2025-01-13", "2025-01-13 10:00:00"),
        ("E5", "S0002", "go_live", "2025-02-17", "2025-02-17 10:00:00"),
        ("E6", "S0003", "contract_signed", "2025-01-13", "2025-01-13 10:00:00"),
        ("E7", "S0003", "users_invited", "2025-02-01", "2025-02-01 10:00:00"),
        ("E8", "S0003", "go_live", "2025-02-24", "2025-03-05 10:00:00"),  # recorded later
        ("E9", "S0004", "contract_signed", "2025-01-06", "2025-01-06 10:00:00"),
    ],
    "logins": [
        ("U4", "S0001", "2025-01-18"),  # before go-live: does not count
        ("U1", "S0001", "2025-01-20"),
        ("U2", "S0001", "2025-01-21"),
        ("U3", "S0001", "2025-01-23"),
        ("U1", "S0001", "2025-01-28"),
        ("U1", "S0001", "2025-02-04"),
        ("U2", "S0001", "2025-02-05"),
        ("U1", "S0001", "2025-02-12"),
        ("U3", "S0001", "2025-02-13"),
        ("U5", "S0002", "2025-02-18"),
        ("U7", "S0004", "2025-02-03"),
        ("U8", "S0004", "2025-02-04"),
    ],
    "orders": [
        ("O1", "S0001", "U1", "2025-01-22 11:00:00", 3),
        ("O1", "S0001", "U1", "2025-01-22 11:00:00", 3),  # duplicate record
        ("O2", "S0001", "U1", "2025-01-28 11:00:00", 2),
        ("O3", "S0001", "U2", "2025-02-04 11:00:00", 4),
        ("O4", "S0001", "U3", "2025-02-12 11:00:00", 1),
        ("O5", "S0004", "U7", "2025-02-03 11:00:00", 2),
        ("O6", "S0004", "U7", "2025-02-10 11:00:00", 2),
        ("O7", "S0001", "U1", "2025-03-03 11:00:00", 5),  # after the as-of date
    ],
    "tickets": [
        ("T1", "S0001", "2025-01-21 09:00:00", "2025-01-22 09:00:00", "how_to", "low"),
    ],
}


@pytest.fixture(scope="session")
def con(tmp_path_factory):
    folder = tmp_path_factory.mktemp("raw")
    for name, columns in TABLES.items():
        with open(folder / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(columns)
            w.writerows(RAW[name])
    return build_models(load_raw(folder), AS_OF)
