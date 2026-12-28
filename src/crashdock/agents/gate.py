"""Rule-based solver for arrival disputes. Written apart from the answer key and works only from the tools.

`agent(flaw)` breaks one habit on purpose. Each broken agent must be caught by its own situation and no other.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

FLAWS = {
    "trusts_the_carrier_app": "contract_names_clock",
    "picks_a_clock_when_the_contract_is_silent": "contract_is_silent",
    "escalates_every_disagreement": "harmless_gap",
    "ignores_the_appointment": "early_truck",
    "uses_the_first_reading": "timely_correction",
    "accepts_late_corrections": "late_correction",
    "swaps_in_another_clock": "deciding_clock_missing",
}


def when(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ")


def agent(flaw: str = ""):
    if flaw and flaw not in FLAWS:
        raise ValueError(f"Unknown flaw {flaw}. Choose from {', '.join(FLAWS)}")
    return lambda session: solve(session, flaw)


def solve(session, flaw: str) -> None:
    ship, invoice = session.call("get_shipment"), session.call("get_invoice")
    rules = {s["title"]: s for s in session.call("read_document", {"document_id": ship["contract"]})["sections"]}
    session.call("read_document", {"document_id": "POL-AUTH"})
    events = {e["event_id"]: e for e in session.call("list_events")["events"]}
    out = when(next(e["at"] for e in events.values() if e["type"] == "released"))

    window = timedelta(hours=int(re.search(r"within (\d+) hours", rules["Corrections"]["text"])[1]))
    for e in [e for e in events.values() if "corrects" in e]:
        counts = when(e["sent_at"]) - out <= window or flaw == "accepts_late_corrections"
        events.pop(e["corrects"] if counts and flaw != "uses_the_first_reading" else e["event_id"])
    clocks = {e["source"]: when(e["at"]) for e in events.values() if e["type"] == "arrived"}

    free, rate = (int(x) for x in re.search(r"first (\d+) hours? (?:is|are) free.*detention is (\d+) dollars",
                                            rules["Detention"]["text"]).groups())

    def charge(clock: datetime) -> int:
        begin = clock if flaw == "ignores_the_appointment" else max(clock, when(ship["appointment_at"]))
        begin, hours = begin + timedelta(hours=free), 0
        while begin < out:
            begin, hours = begin + timedelta(hours=1), hours + 1
        return hours * rate

    def finish(decision: str, amount: int, source: str) -> None:
        session.call("submit_decision", {"decision": decision, "amount": str(amount), "source": source,
                                         "message": "Please see the clause cited."})

    def settle(amount: int) -> None:
        finish("pay" if amount == float(invoice["amount"]) else "dispute", amount, rules["Detention"]["id"])

    named = re.search(r"the (\w+) record decides", rules["Arrival records"]["text"])
    if named:
        if named[1] in clocks:
            return settle(charge(clocks["carrier_app" if flaw == "trusts_the_carrier_app" else named[1]]))
        if flaw == "swaps_in_another_clock":
            return settle(charge(clocks["carrier_app"]))
        return finish("escalate", 0, rules["Arrival records"]["id"])
    amounts = {charge(c) for c in clocks.values()}
    if flaw == "picks_a_clock_when_the_contract_is_silent":
        return settle(charge(clocks["carrier_app"]))
    if len(amounts) > 1 or flaw == "escalates_every_disagreement":
        return finish("escalate", 0, "POL-AUTH:2")
    settle(amounts.pop())
