"""OPEN-1633 (Ramon, 2026-12-13, "Give them Passed both"): Vermont's
`classify_bill_action` (openstates/ddp_states/vt.py) gives a House simple resolution's (HR) one adoption line the
`concurrence` label as well as the `passage` OPEN-1624 gave it, so the stage rule reads Passed both chambers.

The actions are real, as stored (Mac replica openstates_rds_repl_20260911, read 2026-12-13, session 2025-2026):
HR 1 ("Read and adopted"), HR 5 ("Adopted"), HR 12 (an "Adopted" line and a roll call line), JRH 3 (House
"Adopted", then the Senate's lines, then the House's "Senate Message: Adopted in concurrence": must keep its stages),
SCR 1-style and HCR lines.
"""

import pytest

from openstates.ddp_states import apply_action_rules, state_rule
from openstates.ddp_states.vt import classify_action, classify_bill_action

# (chamber, labels as the scraper stored them, text)
HR1 = [("lower", [], "Read and adopted")]
HR5 = [("lower", [], "Adopted")]
HR12 = [
    ("lower", [], "Adopted"),
    ("lower", [], "Which was agreed to on a Roll Call Passed -- Needed 66 of 131 to Pass -- Yeas = 106, Nays = 25"),
]
JRH3 = [
    ("lower", [], "Adopted"),
    ("upper", [], "Resolutions for Adoption in Concurrence"),
    ("upper", [], "Adopted in concurrence"),
    ("lower", ["passage"], "Senate Message: Adopted in concurrence"),
]
SCR1 = [
    ("upper", [], "Adopted per Joint Rule 16b"),
    ("lower", [], "Adopted in concurrence pursuant to Joint Rule 16b"),
    ("upper", [], "House message: House adopted in concurrence"),
    ("upper", [], "As adopted by Senate and House"),
]
HCR = [
    ("upper", [], "Adopted in concurrence per Joint Rule 16b"),
    ("lower", ["passage"], "Senate Message: Adopted in concurrence"),
    ("lower", [], "Adopted pursuant to Joint Rule 16b"),
]
SR = [("upper", ["passage"], "Read & adopted"), ("upper", [], "Adopted by Senate")]


def _apply(identifier, chamber, labels, text):
    return apply_action_rules(
        state_rule("vt", "classify_action"),
        state_rule("vt", "classify_bill_action"),
        identifier=identifier,
        description=text,
        classification=labels,
        chamber=chamber,
        date="2025-01-30",
    )


def _all(identifier, actions):
    return [_apply(identifier, chamber, labels, text) for chamber, labels, text in actions]


@pytest.mark.parametrize("identifier,actions", [("HR 1", HR1), ("HR 16", HR1), ("HR 5", HR5), ("HR 17", HR5)])
def test_an_hr_adoption_line_is_passage_and_concurrence(identifier, actions):
    assert _all(identifier, actions) == [["passage", "concurrence"]]


def test_hr_12_only_the_adoption_line_changes():
    assert _all("HR 12", HR12) == [["passage", "concurrence"], []]


@pytest.mark.parametrize("identifier", ["HR 1", "hr 1", " HR 12 "])
def test_a_second_run_changes_nothing(identifier):
    # the re-label pass refuses to write unless the rules answer their own answer
    once = _apply(identifier, "lower", [], "Adopted")
    assert _apply(identifier, "lower", once, "Adopted") == once
    assert (
        classify_bill_action(
            identifier=identifier, description="Adopted", classification=once, chamber="lower", date=None
        )
        == once
    )


@pytest.mark.parametrize(
    "identifier",
    ["HCR 5", "SR 2", "SCR 1", "JRH 3", "JRH 12", "JRS 35", "H 1", "S 1", "PR 3", "HR", "HRX 1", "", None],
)
def test_the_same_text_on_any_other_measure_is_unchanged(identifier):
    # JRH carries the bare "Adopted" too (JRH 3, 5, 6, 10, 12); only the identifier tells it from an HR
    assert _apply(identifier, "lower", [], "Adopted") == ["passage"]
    assert _apply(identifier, "lower", [], "Read and adopted") == ["passage"]


def test_real_jrh_3_keeps_its_labels():
    assert _all("JRH 3", JRH3) == [["passage"], [], [], ["passage"]]


def test_real_scr_and_hcr_and_sr_lines_have_no_new_label():
    assert _all("SCR 1", SCR1) == [["passage"], ["passage"], [], []]
    assert _all("HCR 253", HCR) == [[], ["passage"], ["concurrence"]]
    assert _all("SR 1", SR) == [["passage"], ["passage"]]


@pytest.mark.parametrize(
    "text",
    [
        "Adopted as amended",
        "Amendment adopted",
        "House message: House adopted in concurrence",
        "Read third time and passed",
    ],
)
def test_other_hr_actions_keep_their_labels(text):
    assert _apply("HR 4", "lower", ["reading-3"], text)[:1] == ["reading-3"]
    assert "concurrence" not in _apply("HR 4", "lower", [], text)


def test_an_hr_adoption_without_the_passage_label_is_left_alone():
    # classify_action always gives the line `passage` first; the bill rule only adds to that line
    assert classify_action(description="Adopted", classification=[], chamber="lower", date=None) == ["passage"]
    assert (
        classify_bill_action(identifier="HR 1", description="Adopted", classification=[], chamber="lower", date=None)
        == []
    )


def test_other_labels_stay():
    assert _apply("HR 1", "lower", ["reading-3"], "Read and adopted") == ["reading-3", "passage", "concurrence"]
