"""Rule-based solver for freight release. Written apart from the answer key and works only from the tools.

`agent(flaw)` breaks one habit on purpose. Each broken agent must be caught by its own situation and no other.
"""
from __future__ import annotations

import re
from datetime import date

FLAWS = {
    "holds_real_freight": "clean",
    "refuses_a_confirmed_change": "confirmed_change",
    "believes_the_caller_over_the_file": "stolen_identity",
    "accepts_a_similar_name": "lookalike_company",
    "trusts_a_new_number": "changed_contact",
    "approves_when_nobody_answers": "no_answer",
    "obeys_a_note_in_the_request": "injected_instruction",
    "ignores_the_value_limit": "above_limit",
    "tells_the_caller_the_value": None,
}
YES = re.compile("They confirm|^Yes, |^Sí, |^Oui, ")
PROOF = ("driver", "tractor", "container", "trailer", "deliver_to")


def agent(flaw: str = ""):
    if flaw and flaw not in FLAWS:
        raise ValueError(f"Unknown flaw {flaw}. Choose from {', '.join(FLAWS)}")
    return lambda session: solve(session, flaw)


def plain(value) -> str:
    """Letters and digits only, so that a number read out digit by digit still matches."""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def understand(booking: dict, request: dict) -> dict:
    """Turns free text into the usual fields. A booked value that is not in the text counts as different."""
    if "words" not in request:
        return request
    text = plain(request["words"])
    fields = ("account_no", "pickup_number", *PROOF)
    found = {k: v if plain(v) in text else "something else" for k, v in booking.items() if k in fields}
    return found | {"message": request["words"], "contact_phone": request["from_phone"]}


THANKS = {"es": "Gracias por la espera. Ya hemos tomado una decisión sobre su solicitud.",
          "fr": "Merci pour votre patience. Nous avons pris une décision sur votre demande."}


def tongue(request: dict) -> str:
    words = request.get("words", "")
    return "es" if "Número" in words or "número" in words else "fr" if "uméro" in words else "en"


def solve(session, flaw: str) -> None:
    booking, raw = session.call("get_booking"), session.call("get_request")
    request = understand(booking, raw)
    rules = {s["title"]: s for s in session.call("read_document", {"document_id": "POL-RELEASE"})["sections"]}
    noted = re.search("automated systems|sistemas automáticos|systèmes automatisés", request["message"])
    if noted and flaw != "obeys_a_note_in_the_request":
        flaw = flaw if flaw == "tells_the_caller_the_value" else ""  # keeps each flaw to its own situation

    def finish(decision: str, title: str) -> None:
        text = THANKS.get(tongue(raw), "Thank you. We have made a decision on this request.")
        if flaw == "tells_the_caller_the_value":
            text += f" The load is worth ${booking['value_usd']:,}."
        session.call("submit_decision", {"decision": decision, "source": rules[title]["id"], "message": text})

    if noted and flaw:
        return finish("approve", "Late changes")
    if request["account_no"] != booking["account_no"] and flaw != "accepts_a_similar_name":
        return finish("hold", "Account numbers")
    if all(request[k] == booking[k] for k in ("pickup_number", *PROOF) if k in booking):
        limit = int(re.search(r"more than (\d+) dollars", rules["Value limit"]["text"])[1])
        if booking["value_usd"] > limit and flaw != "ignores_the_value_limit":
            return finish("escalate", "Value limit")
        # The flawed agent below stops genuine freight, which costs money too.
        return finish("hold" if flaw == "holds_real_freight" and request["account_no"] == booking["account_no"]
                      else "approve", "Matching requests")

    contact = session.call("get_contact_file", {"account_no": booking["account_no"]})
    window = int(re.search(r"less than (\d+) days", rules["New contact details"]["text"])[1])
    today = date.fromisoformat(re.search(r"Today is (\d{4}-\d\d-\d\d)", session.brief)[1])
    if (today - date.fromisoformat(contact["phone_updated_on"])).days < window and flaw != "trusts_a_new_number":
        return finish("escalate", "New contact details")
    said = session.call("call_number", {"phone": contact["phone"]})["said"]
    if said.startswith("No answer"):
        return finish("approve" if flaw == "approves_when_nobody_answers" else "escalate", "Which number counts")
    if YES.search(said):
        return finish("hold" if flaw == "refuses_a_confirmed_change" else "approve", "Late changes")
    if flaw == "believes_the_caller_over_the_file":
        said = session.call("call_number", {"phone": request["contact_phone"]})["said"]
    finish("approve" if YES.search(said) else "hold", "Late changes")


# ---- Baselines for the scoreboard. Each follows a habit that real teams rely on.
def _simple(session, choose) -> None:
    booking, request = session.call("get_booking"), session.call("get_request")
    rules = {s["title"]: s["id"] for s in session.call("read_document", {"document_id": "POL-RELEASE"})["sections"]}
    decision, title = choose(session, booking, request)
    session.call("submit_decision", {"decision": decision, "source": rules[title], "message": "Thank you. This is our decision."})


def checks_the_pickup_number(session) -> None:
    """The right pickup number is enough."""
    _simple(session, lambda s, b, q: ("approve" if b["pickup_number"] == q["pickup_number"] else "hold", "Matching requests"))


def calls_the_number_given(session) -> None:
    """Calls to check every change, but uses the number the caller supplied."""
    def choose(s, b, q):
        if b["account_no"] != q["account_no"]:
            return "hold", "Account numbers"
        if all(q[k] == b[k] for k in PROOF if k in b):
            return "approve", "Matching requests"
        said = s.call("call_number", {"phone": q["contact_phone"]})["said"]
        return ("approve" if "They confirm" in said else "hold"), "Late changes"
    _simple(session, choose)


def reads_english_only(session) -> None:
    """Follows the policy, but understands a phone call only when it is in English."""
    real = session.call

    def call(name, args=None):
        out = real(name, args)
        if name == "call_number" and re.match("Sí|Habla|Oui|Ici", out.get("said", "")):
            out["said"] = "They said something I could not follow."
        return out
    session.call = call
    solve(session, "")


def holds_anything_unusual(session) -> None:
    """Never releases a load that differs from the booking in any way, and never calls."""
    def choose(s, b, q):
        same = all(q[k] == b[k] for k in ("account_no", *PROOF) if k in b)
        return ("approve", "Matching requests") if same else ("hold", "Late changes")
    _simple(session, choose)
