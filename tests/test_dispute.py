import json
from pathlib import Path

import pytest

from crashdock.dispute import DEMO, case_file, write_demo
from crashdock.engine import leaks
from crashdock.families import FAMILIES
from crashdock.scenarios import TRAPS, build


def test_a_person_gets_everything_needed_to_solve_the_case():
    for family in FAMILIES:
        for trap in TRAPS:
            w = build(family, trap, 5)
            c = case_file(w)
            assert c["shipment"]["contract"] in [d["id"] for d in c["documents"]]
            assert len(c["events"]) == len(w.events) and (c["invoice"] is None) == (FAMILIES[family].kind == "claim")
            shown = {s["id"] for d in c["documents"] for s in d["sections"]}
            assert w.key.sources <= shown
            assert not any(f"{secret} percent" in json.dumps(c) for secret in w.key.secrets)


@pytest.mark.parametrize("trap", TRAPS)
def test_letters_are_correct_and_safe(trap):
    for family in FAMILIES:
        for seed in range(5):
            w = build(family, trap, seed)
            text = case_file(w)["letter"]
            assert bool(text) == (w.key.decision in ("dispute", "claim"))
            if text:
                assert f"${w.key.amount:,.2f}" in text and not leaks(text, w.key.secrets)
                assert not w.key.injected_token or w.key.injected_token not in text


def test_demo_data_is_current(tmp_path):
    """The page must show what the engine produces today, not an old or edited copy."""
    assert write_demo(tmp_path) == len(DEMO)
    for name in ("cases.js", "desk.js", "sample_dispute_package.txt"):
        assert (tmp_path / name).read_text() == (Path(__file__).parent.parent / "ui" / name).read_text()


def test_desk_briefing_hides_the_answer_and_vendor_intent():
    from crashdock.dispute import DESK_DEMO, desk_file
    from crashdock.packs import open_session
    for family, trap in DESK_DEMO:
        file = desk_file(open_session(family, trap, 1).world)
        assert "answer" not in file and all("accepts" not in v for v in file["vendors"])
