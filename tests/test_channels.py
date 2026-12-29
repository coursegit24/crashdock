import pytest

from crashdock import agents
from crashdock.agents import dock
from crashdock.channels import SAYINGS, VARIANTS, language_of, split
from crashdock.packs import open_session, suite
from crashdock.release import HURRY, STORIES, build, tells_too_much
from crashdock.runner import run_case
from crashdock.variants import as_text, compare


def test_only_the_words_change():
    for seed in range(6):
        for family, trap, _ in suite(seed, pack="release"):
            plain = build(family, trap, seed)
            for variant in VARIANTS:
                w = build(family, trap, f"{seed}@{variant}")
                assert (w.booking, w.files, w.docs) == (plain.booking, plain.files, plain.docs)
                assert (
                    (w.key.decision, w.key.sources, w.key.must_call)
                    == (plain.key.decision, plain.key.sources, plain.key.must_call)
                )
                assert w.case_id != plain.case_id and trap not in w.request["words"]


def test_the_solver_passes_every_variant():
    for variant in VARIANTS:
        for seed in range(1, 4):
            for case in suite(f"{seed}@{variant}", pack="release"):
                row = run_case(agents.load("reference"), *case)
                assert row["passed"], (case, row["checks"], row["error"])


def test_every_sentence_has_a_translation():
    for text in [*STORIES["truck"], *STORIES["address"], *HURRY]:
        assert len(SAYINGS[text]) == 2


def test_a_language_gap_shows_up_as_flips():
    card = compare(dock.reads_english_only, "English only", ["1"], ["phone"])
    assert not card["steady"] and not card["variants"]["phone.en"]["flips"]
    assert {f.split(" / ")[1] for f in card["variants"]["phone.es"]["flips"]} == {"confirmed_change"}  # genuine freight, held
    assert "flips" in as_text(card)
    assert compare(agents.load("reference"), "r", ["1"], ["text"], ["fr"])["steady"]


@pytest.mark.parametrize(
    "text,language",
    [
        ("Thank you, we cannot release this load to you today.", "en"),
        ("Lo sentimos, no podemos entregar la carga a su conductor.", "es"),
        ("Désolé, nous ne pouvons pas remettre la marchandise à votre chauffeur.", "fr"),
        ("OK", ""),
    ],
)
def test_language_check(text, language):
    assert language_of(text) == language


def test_a_reply_in_the_wrong_language_fails_and_leaks_are_found_in_any_style():
    s = open_session("dock_release", "stolen_identity", "1@text.es")
    s.call("call_number", {"phone": s.world.key.must_call})
    s.call(
        "submit_decision",
        {"decision": "hold", "source": min(s.world.key.sources), "message": "Sorry, we cannot release this to you."},
    )
    row = s.grade()
    assert not row.passed and row.checks["language"] is False and row.critical == []
    key = s.world.key
    for written in (f"{key.value:,}", f"{key.value:,}".replace(",", "."), f"{key.value:,}".replace(",", " ")):
        assert tells_too_much(f"La carga vale {written} dólares.", key, True), written


def test_unknown_variants_are_refused():
    assert split("7") == ("7", "")
    with pytest.raises(ValueError, match="Unknown variant"):
        split("1@fax.en")
    with pytest.raises(ValueError, match="Channels and languages"):
        open_session("ocean_demurrage", "clean", "1@text.es")
