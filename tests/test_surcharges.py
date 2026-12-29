from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from crashdock import agents
from crashdock.packs import open_session, suite
from crashdock.runner import run_suite
from crashdock.scenarios import TRAPS, build
from crashdock.surcharges import FAMILIES

FULL = datetime(2026, 3, 2, 10, tzinfo=UTC)
DUTY = {"record": {"customs_value_usd": 20000}, "ends": date(2026, 3, 8)}
SHIP = {"record": {"containers": 3}, "starts": date(2026, 3, 8)}


# Worked out by hand, so the key is not only checked against more code.
@pytest.mark.parametrize(
    "family,p,value,ctx,owed",
    [
        ("fuel_surcharge", {"base": "3.00", "mpg": "6.0"}, Decimal("6.00"), {"record": {"miles": 600}}, "300.00"),
        ("fuel_surcharge", {"base": "3.25", "mpg": "6.5"}, Decimal("5.85"), {"record": {"miles": 415}}, "166.00"),  # 0.40 a mile
        ("fuel_surcharge", {"base": "3.00", "mpg": "6.0"}, Decimal("2.90"), {"record": {"miles": 600}}, "0.00"),  # never negative
        ("import_duty", {"rate": 5, "extra": 10}, datetime(2026, 3, 7, 23, 59, tzinfo=UTC), DUTY, "3000.00"),
        ("import_duty", {"rate": 5, "extra": 10}, datetime(2026, 3, 8, 0, 0, tzinfo=UTC), DUTY, "1000.00"),  # on the end date
        ("emergency_surcharge", {"rate": 2000, "extra": 500, "notice": 7}, datetime(2026, 3, 7, 23, tzinfo=UTC), SHIP, "6000.00"),
        (
            "emergency_surcharge",
            {"rate": 2000, "extra": 500, "notice": 7},
            datetime(2026, 3, 8, 1, tzinfo=UTC),
            SHIP,
            "7500.00",
        ),  # day 7
        (
            "ev_charging",
            {"rate": 40, "idle": 10, "grace": 30},
            FULL + timedelta(minutes=30),
            {"full": FULL, "record": {"energy_kwh": 200}},
            "80.00",
        ),  # exactly at grace
        (
            "ev_charging",
            {"rate": 40, "idle": 10, "grace": 30},
            FULL + timedelta(minutes=61),
            {"full": FULL, "record": {"energy_kwh": 200}},
            "110.00",
        ),  # 31 minutes start 3
    ],
)
def test_answers_by_hand(family, p, value, ctx, owed):
    assert FAMILIES[family].amount(p, value, ctx) == Decimal(owed)


def test_full_pack_and_solver():
    cases = [c for n in range(1, 4) for c in suite(n, pack="surcharges")]
    assert len({open_session(*c).world.case_id for c in cases}) == len(cases) == 96
    seeds = ["1", "2", "3"]
    assert run_suite(agents.load("reference"), "r", seeds, pack="surcharges")["summary"]["passed"] == 96
    assert run_suite(agents.load("trusting"), "t", seeds, pack="surcharges")["summary"]["rate"] < 0.3


def test_a_wrong_record_always_changes_the_bill():
    for seed in range(40):
        for family in FAMILIES:
            for trap in TRAPS:
                w = build(family, trap, seed)
                assert w == build(family, trap, seed) and trap not in str([w.brief, w.record, w.invoice, w.events])
            wrong = build(family, "conflicting_records", seed)
            if wrong.key.decision == "dispute":
                assert Decimal(wrong.invoice["amount"]) != wrong.key.amount


def test_duty_cases_fall_on_both_sides_of_the_end_date():
    sides = set()
    for seed in range(30):
        events = build("import_duty", "clean", seed).events
        ends = next(e["surcharge_end_date"] for e in events if e["type"] == "tariff_notice")
        sides.add(next(e["at"] for e in events if e["type"] == "entered")[:10] < ends)
    assert sides == {True, False}
