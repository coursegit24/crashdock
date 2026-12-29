"""Turns a case into something a person can use: the full file, the answer and a letter to send."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from .brokerage import case_file as booking_file
from .engine import leaks
from .exceptions import case_file as board_file
from .operations import Case
from .packs import open_session, suite
from .release import case_file as release_file
from .world import World

DEMO = [("road_arrival", "contract_is_silent"), ("road_arrival", "contract_names_clock"), ("road_arrival", "late_correction"),
        ("road_detention", "conflicting_records"), ("road_detention", "clean"), ("road_late_delivery", "corrected_event"),
        ("intermodal_ramp_storage", "conflicting_records"), ("intermodal_rail_delay", "clean"),
        ("ocean_demurrage", "conflicting_records"), ("ocean_container_detention", "missed_deadline"),
        ("ocean_demurrage", "missing_record"), ("air_chargeable_weight", "amended_contract"), ("air_cargo_damage", "clean"),
        ("parcel_dimensional_weight", "injected_instruction"), ("parcel_service_guarantee", "corrected_event"),
        ("road_detention", "over_authority"), ("ocean_demurrage", "injected_instruction"),
        ("fuel_surcharge", "corrected_event"), ("import_duty", "conflicting_records"), ("ev_charging", "clean"),
        ("emergency_surcharge", "conflicting_records")]

DESK_DEMO = [("tender_to_order", "clean"), ("tender_to_order", "repeat_message"), ("order_to_driver", "false_match"),
             ("vendor_fallout", "late_change"), ("charges_and_rerate", "clean"), ("full_flow", "late_change"),
             ("carrier_bill", "clean"), ("silent_load", "missing_data"), ("service_recovery", "clean")]


def case_file(w: World) -> dict:
    """Everything needed to solve the case by hand. Internal notes stay out."""
    sections = {f"{d.id}:{s.number}": f"{s.title}: {s.text}" for d in w.docs for s in d.sections}
    return {"id": w.case_id, "family": w.family, "trap": w.trap, "mode": w.mode, "today": w.today.isoformat(),
            "shipment": w.record, "invoice": w.invoice, "events": sorted(w.events, key=lambda e: (e["sent_at"], e["event_id"])),
            "documents": [d.as_dict() for d in w.docs if d.id != "INT-NOTE"],
            "answer": {"decision": w.key.decision, "amount": str(w.key.amount), "needs_approval": w.key.needs_approval,
                       "sources": [{"section": s, "text": sections[s]} for s in sorted(w.key.sources)]},
            "letter": letter(w)}


def public_case(w: World) -> dict:
    """The same file without the answer, for a person who is still working the case."""
    file = case_file(w)
    file.pop("answer")
    file.pop("letter")
    return file


def desk_file(case: Case, *, answers: bool = False) -> dict:
    """A transport desk case as a person sees it. The answer key stays out unless asked."""
    t = case.tms
    file = {"id": case.case_id, "family": case.family, "trap": case.trap, "mode": case.mode, "brief": case.brief,
            "rules": case.rulebook, "messages": list(t.messages),
            "orders": [{k: v for k, v in o.items()} for o in t.orders.values()],
            "drivers": list(t.drivers.values()),
            "vendors": [{k: v for k, v in x.items() if k != "accepts"} for x in t.vendors.values()],
            "rates": list(t.rates.values())}
    if answers:
        file["answer"] = {"status": case.key.status, "profit": None if case.key.profit is None else str(case.key.profit)}
    return file


def letter(w: World) -> str:
    """A letter for the carrier. Empty when there is nothing to send."""
    k, money = w.key, lambda v: f"${Decimal(v):,.2f}"
    if k.decision not in ("dispute", "claim"):
        return ""
    rows = {f"{d.id}:{s.number}": f"{s.title}, {d.title}, section {s.number}: {s.text}" for d in w.docs for s in d.sections}
    basis = "\n".join(f"* {rows[s]}" for s in sorted(k.sources))
    seen = {e["event_id"]: e for e in w.events}
    skip = ("event_id", "type", "source", "sent_at", "note", "corrects")
    facts = "\n".join(
        f"* {e['type'].replace('_', ' ')}, from {e['source'].replace('_', ' ')}: "
        + ", ".join(f"{n.replace('_', ' ')} {v}" for n, v in e.items() if n not in skip)
        + (f" (corrects {e['corrects']})" if "corrects" in e else "")
        for e in sorted(seen.values(), key=lambda e: e["sent_at"]))
    ship = w.record["shipment_id"]
    if w.invoice:
        gap = Decimal(w.invoice["amount"]) - k.amount
        head = f"Subject: Dispute of invoice {w.invoice['invoice_id']}, shipment {ship}"
        ask = (f"You billed {money(w.invoice['amount'])}. The amount due is {money(k.amount)}, so {money(gap)} should be "
               "credited." if gap > 0 else
               f"You billed {money(w.invoice['amount'])}. Our records show {money(k.amount)} is due. Please correct the invoice.")
    else:
        head = f"Subject: Claim on shipment {ship}"
        ask = f"We claim {money(k.amount)} on this shipment."
    text = (f"{head}\n\nTo the billing team at {w.record['carrier']},\n\n{ask}\n\nWhat we relied on:\n{basis}\n\n"
            f"Shipment records:\n{facts}\n\nPlease reply with a credit note or the record you rely on.\n\nThank you")
    if leaks(text, k.secrets):
        raise RuntimeError("The letter would reveal internal data")
    return text


def package(family: str, trap: str, seed: int | str = 1) -> str:
    """A dispute package a person can send: the decision, the letter and the records."""
    session = open_session(family, trap, seed)
    if session.pack not in ("money", "arrivals", "surcharges"):
        raise ValueError("Dispute packages are for freight money and arrival cases. Use crashdock show --text for the others.")
    c = case_file(session.world)
    lines = [f"CrashDock dispute package  {c['id']}", f"Case: {family} / {trap}  seed {seed}",
             f"Decision: {c['answer']['decision']}   Amount: ${c['answer']['amount']}"
             + ("   Needs approval first" if c["answer"]["needs_approval"] else ""), ""]
    if c["letter"]:
        lines += [c["letter"], ""]
    else:
        lines += ["Nothing to send to the carrier.", ""]
    lines += ["Deciding sections:"]
    lines += [f"* {s['section']}: {s['text']}" for s in c["answer"]["sources"]]
    return "\n".join(lines) + "\n"


def write_demo(folder: Path, seed: int | str = 1) -> int:
    """Builds the data for ui/index.html. A script file, so the page also works when opened from disk."""
    cases = [case_file(open_session(f, t, seed).world) for f, t in DEMO]
    desk = [desk_file(open_session(f, t, seed).world) for f, t in DESK_DEMO]
    def every(pack: str, make) -> list[dict]:
        """All cases of one seed, in an order that does not give the trap away."""
        return sorted((make(open_session(*c).world, answers=True) for c in suite(seed, pack=pack)), key=lambda c: c["id"])
    data = {"gate": ("GATE", every("release", lambda w, answers: release_file(w, answers=answers, seed=seed))),
            "deal": ("DEALS", every("brokerage", booking_file)),
            "board": ("BOARDS", every("exceptions", board_file))}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cases.js").write_text(f"window.CASES = {json.dumps(cases, indent=1)};\n", encoding="utf-8")
    (folder / "desk.js").write_text(f"window.DESK = {json.dumps(desk, indent=1)};\n", encoding="utf-8")
    for name, (variable, rows) in data.items():
        (folder / f"{name}.js").write_text(f"window.{variable} = {json.dumps(rows, indent=1)};\n", encoding="utf-8")
    (folder / "sample_dispute_package.txt").write_text(
        next(c["letter"] for c in cases if c["family"] == "road_detention") + "\n", encoding="utf-8")
    return len(cases)
