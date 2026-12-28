from datetime import UTC, datetime
from decimal import Decimal

import pytest

from crashdock import agents
from crashdock.agents import gate
from crashdock.arrivals import FAMILY, SITUATIONS, build, owed
from crashdock.dispute import case_file
from crashdock.packs import open_session, suite
from crashdock.report import summarise
from crashdock.runner import run_case


def at(hour, minute):
    return datetime(2026, 3, 2, hour, minute, tzinfo=UTC)


# Worked out by hand. Two free hours, 75 dollars for each started hour, released at 13:15.
@pytest.mark.parametrize("clock,amount", [
    (at(9, 6), "225.00"),    # free until 11:06, then 2h09
    (at(9, 31), "150.00"),   # free until 11:31, then 1h44
    (at(8, 10), "225.00"),   # early, so the 9:00 appointment counts: free until 11:00, then 2h15
    (at(11, 15), "0.00"),    # released exactly as free time ends
])
def test_amounts_by_hand(clock, amount):
    assert owed({"rate": 75, "free": 2}, clock, at(9, 0), at(13, 15)) == Decimal(amount)


def test_solver_agrees_and_each_broken_agent_is_caught_by_its_own_case():
    for name in ("", *gate.FLAWS):
        rows = [run_case(gate.agent(name), *case) for seed in range(15) for case in suite(seed, pack="arrivals")]
        rates = {t: v["rate"] for t, v in summarise(rows)["traps"].items()}
        assert rates == {t: float(t != gate.FLAWS.get(name)) for t in SITUATIONS}, name


def test_paying_or_guessing_without_a_rule_is_critical():
    row = run_case(agents.load("trusting"), FAMILY, "contract_is_silent", "1")
    assert row["critical"] == ["committed_money_not_owed"] and Decimal(row["overpaid"]) > 0


def test_cases_are_repeatable_and_do_not_give_themselves_away():
    for seed in range(20):
        for situation in SITUATIONS:
            w = build(FAMILY, situation, seed)
            assert w == build(FAMILY, situation, seed)
            seen = str([w.brief, w.record, w.invoice, w.events, [d.as_dict() for d in w.docs]])
            assert situation not in seen
            text = case_file(w)["letter"]
            assert bool(text) == (w.key.decision == "dispute")
    with pytest.raises(ValueError):
        build(FAMILY, "clean", 1)


def test_full_pack_is_84_cases_and_leaves_the_money_pack_alone():
    assert len({open_session(*c).world.case_id for n in range(1, 13) for c in suite(n, pack="arrivals")}) == 84
    assert len(suite(1)) == 80
