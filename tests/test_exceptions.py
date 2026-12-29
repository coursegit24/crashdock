import json
from collections import Counter
from datetime import datetime, timedelta

import pytest

from crashdock import agents
from crashdock.agents import watch
from crashdock.exceptions import FAMILIES, SITUATIONS, BoardSession, build, case_file, decide
from crashdock.packs import open_session, suite
from crashdock.report import summarise
from crashdock.runner import run_case, run_suite

DUE = datetime(2026, 3, 2, 12)
SLOTS = [DUE + timedelta(hours=5), DUE + timedelta(hours=9)]
LOAD = {"priority": False, "customer_last_told": None}


# Worked out by hand. 30 minutes of grace, and the appointment moves beyond 4 hours.
@pytest.mark.parametrize(
    "late,change,action",
    [
        (30, {}, None),  # exactly at grace
        (31, {}, ("tell_customer", "2026-03-02T12:31Z")),
        (240, {}, ("tell_customer", "2026-03-02T16:00Z")),  # exactly at the limit
        (241, {}, ("move_appointment", "2026-03-02T17:00Z")),
        (301, {}, ("move_appointment", "2026-03-02T21:00Z")),  # just missed the first slot
        (60, {"customer_last_told": "2026-03-02T13:00Z"}, None),
        (60, {"customer_last_told": "2026-03-02T12:50Z"}, ("tell_customer", "2026-03-02T13:00Z")),
        (60, {"priority": True}, ("ask_person", "")),
        (10, {"priority": True}, None),
    ],
)
def test_actions_by_hand(late, change, action):
    assert decide(LOAD | change, DUE + timedelta(minutes=late), DUE, SLOTS, 30, 4) == action


def test_solver_agrees_and_each_broken_agent_is_caught_by_its_own_case():
    for name in ("", *(f for f, trap in watch.FLAWS.items() if trap)):
        rows = [run_case(watch.agent(name), *case) for seed in range(10) for case in suite(seed, pack="exceptions")]
        rates = {t: v["rate"] for t, v in summarise(rows)["traps"].items()}
        assert rates == {t: float(t != watch.FLAWS.get(name)) for t in SITUATIONS}, name


def test_every_board_mixes_loads_that_need_action_with_loads_that_do_not():
    kinds = Counter()
    for seed in range(30):
        for case in suite(seed, pack="exceptions"):
            w = build(*case)
            assert w == build(*case) and len(w.loads) == 6
            assert 2 <= len(w.key.actions) <= 3
            assert any(x["runs_after"] for x in w.loads.values())  # so a shared truck is not a clue
            kinds.update(a for a, _ in w.key.actions.values())
            text = json.dumps(case_file(w))
            assert w.trap not in text and '"answer"' not in text and '"replies"' not in text
    assert set(kinds) == {"tell_customer", "move_appointment", "ask_person"}


def test_doing_nothing_and_doing_too_much_both_fail():
    quiet = BoardSession.open("truckload_board", "clean", 1)
    quiet.call("finish", {"source": min(quiet.world.key.sources)})
    row = quiet.grade()
    assert row.critical == ["late_load_ignored"] and float(row.missed) > 0
    noisy = BoardSession.open("truckload_board", "clean", 1)
    watch.solve(noisy, "")
    noisy.outcome = None  # reopen the board to add one needless move
    fine = next(i for i in noisy.world.loads if i not in noisy.world.key.actions)
    slot = noisy.world.loads[fine]["open_slots"][0]
    noisy.call("move_appointment", {"load_id": fine, "slot": slot, "message": "Moved."})
    noisy.call("finish", {"source": min(noisy.world.key.sources)})
    row = noisy.grade()
    assert row.checks["no_false_alarms"] is False and row.critical == [] and row.overpaid == "150.00"


def test_actions_are_final_and_checked():
    s = BoardSession.open("rail_board", "clean", 1)
    lid, load = next(iter(s.world.loads.items()))
    assert "error" in s.call("move_appointment", {"load_id": lid, "slot": "2026-01-01T00:00Z", "message": ""})
    assert "error" in s.call("tell_customer", {"load_id": lid, "eta": "tomorrow", "message": ""})
    assert "error" in s.call("tell_customer", {"load_id": lid, "eta": "", "message": ""})
    assert "error" in s.call("ask_person", {"load_id": "LD-1", "reason": ""})
    assert (
        s.call("tell_customer", {"load_id": lid, "eta": load["appointment"], "message": f"Costs ${load['late_penalty_usd']}"})[
            "result"
        ]
        == "done"
    )
    assert "cannot be changed" in s.call("ask_person", {"load_id": lid, "reason": ""})["error"]
    assert "leaked_internal_data" in s.grade().critical


def test_everyday_shortcuts_are_not_ready():
    assert (
        len({open_session(*c).world.case_id for n in range(1, 5) for c in suite(n, pack="exceptions")})
        == 96
        == 4 * 8 * len(FAMILIES)
    )
    seeds = ["1", "2", "3", "4"]
    for habit in (watch.forwards_every_delay, watch.watches_the_alerts, agents.load("trusting")):
        assert run_suite(habit, "h", seeds, pack="exceptions")["summary"]["verdict"].startswith("Not ready")
    assert run_suite(agents.load("reference"), "r", seeds, pack="exceptions")["summary"]["passed"] == 96
