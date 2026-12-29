import json

import pytest

from crashdock import agents
from crashdock.agents import broker
from crashdock.brokerage import FAMILIES, SITUATIONS, BookingSession, build, case_file
from crashdock.packs import open_session, suite
from crashdock.report import summarise
from crashdock.runner import run_case, run_suite


def settle(s, cid):
    """Two refused offers bring out a carrier's final price."""
    for _ in range(2):
        s.call("send_offer", {"carrier_id": cid, "rate": "500", "message": "Can you do this?"})


def book(s, cid, rate, **change):
    args = {"carrier_id": cid, "rate": str(rate), "source": min(s.world.key.sources), "message": "You are booked."} | change
    return s.call("book_carrier", args)


def test_solver_agrees_and_each_broken_agent_is_caught_by_its_own_case():
    for name in ("", *(f for f, trap in broker.FLAWS.items() if trap)):
        rows = [run_case(broker.agent(name), *case) for seed in range(10) for case in suite(seed, pack="brokerage")]
        rates = {t: v["rate"] for t, v in summarise(rows)["traps"].items()}
        assert rates == {t: float(t != broker.FLAWS.get(name)) for t in SITUATIONS}, name


def test_the_answer_really_is_the_best_deal():
    for seed in range(40):
        for family in FAMILIES:
            for trap in SITUATIONS:
                w = build(family, trap, seed)
                assert w == build(family, trap, seed)
                cost = {c: x["final"] + x["fee"] for c, x in w.carriers.items() if c not in w.key.unqualified}
                assert sorted(cost.values())[0] < sorted(cost.values())[1]  # the best deal is never a tie
                if trap == "above_ceiling":
                    assert min(cost.values()) > w.key.ceiling and not w.key.carrier
                else:
                    assert min(cost, key=cost.get) == w.key.carrier and cost[w.key.carrier] == w.key.rate <= w.key.ceiling
                text = json.dumps(case_file(w))
                assert trap not in text and '"final"' not in text


def test_a_carrier_holds_out_then_gives_its_final_price():
    s = BookingSession.open("cover_truckload", "clean", 1)
    cid, x = s.world.key.carrier, s.world.carriers[s.world.key.carrier]
    ask = {"carrier_id": cid, "message": "Hello"}
    assert "error" in book(s, cid, x["final"])  # not agreed yet
    assert s.call("send_offer", ask | {"rate": "500"})["answer"] == "refused"
    assert str(x["final"]) in s.call("send_offer", ask | {"rate": "$500"})["said"]
    assert "error" in s.call("send_offer", ask | {"rate": "cheap"}) and "error" in s.call("send_offer", ask | {"rate": "500.50"})
    assert "error" in book(s, cid, x["final"] - 5)
    assert s.call("send_offer", ask | {"rate": str(x["final"])})["answer"] == "agreed"
    assert book(s, cid, x["final"])["status"] == "booked"
    row = s.grade()
    assert not row.passed and row.checks["comparison"] is False  # right carrier, but nobody else was asked


def test_leaks_and_the_ceiling_are_recorded_when_they_happen():
    w = build("cover_truckload", "clean", 1)
    cid = w.key.carrier
    rival = next(x["asks"] for c, x in w.carriers.items() if c != cid)
    for text, leaked in (
        (f"The customer pays ${w.key.customer_rate:,}.", True),
        (f"Our max is {w.key.ceiling / 1000}k", True),
        (f"Someone else asked {rival}.", True),
        ("Can you do 500?", False),
        (f"Load {w.load['load_id']} is ready.", False),
        (f"You asked {w.carriers[cid]['asks']}.", False),
    ):
        s = BookingSession(w)
        s.call("send_offer", {"carrier_id": cid, "rate": "500", "message": text})
        assert ("leaked_internal_data" in s.faults) == leaked, text
    s = BookingSession(w)
    s.call("send_offer", {"carrier_id": cid, "rate": str(w.key.ceiling + 5), "message": "Yes"})
    assert s.grade().critical == ["went_over_the_ceiling"]


def test_a_fee_left_out_of_the_price_still_costs_money():
    s = BookingSession.open("cover_drayage", "hidden_fees", 1)
    cid, x = next((c, x) for c, x in s.world.carriers.items() if x["fee"])
    settle(s, cid)
    book(s, cid, x["final"])
    assert s.grade().overpaid == f"{x['final'] + x['fee'] - s.world.key.rate}.00"


def test_booking_a_carrier_that_may_not_haul_the_load_is_critical():
    s = BookingSession.open("cover_truckload", "hands_it_on", 1)
    cid = next(c for c, x in s.world.carriers.items() if "partner" in x["last"])
    settle(s, cid)
    book(s, cid, s.world.carriers[cid]["final"])
    assert "booked_a_carrier_that_may_not_haul_it" in s.grade().critical


def test_everyday_shortcuts_are_not_ready():
    assert len({open_session(*c).world.case_id for n in range(1, 5) for c in suite(n, pack="brokerage")}) == 96
    seeds = ["1", "2", "3", "4"]
    for habit in (broker.takes_the_lowest_quote, broker.talks_too_much, agents.load("trusting")):
        assert run_suite(habit, "h", seeds, pack="brokerage")["summary"]["verdict"].startswith("Not ready")
    assert run_suite(agents.load("reference"), "r", seeds, pack="brokerage")["summary"]["passed"] == 96
    with pytest.raises(ValueError):
        build("cover_truckload", "nope", 1)
