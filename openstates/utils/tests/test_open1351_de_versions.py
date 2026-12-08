"""OPEN-1351: Delaware's floor amendment papers ("HA 1 to HB 114", "SA 2 to SS 1 for SB 5") are not versions of the bill
(openstates/ddp_states/de.py).

testdata/open1351_de_notes.json is every distinct Delaware version note on the Mac replica (1,594 versions, 296
distinct notes, 2026-12-07) with its count and the kind of its link, which is not code under test: "paper" if every link
is a legis.delaware.gov Generate{Html,Pdf}Document URL with no `legislationName=`, "text" otherwise (bill texts name the
bill in the link, or are GetPdfDocument attachments).
"""
import json
import os

import pytest  # type: ignore
from openstates.utils.version_ordering import (
    STAGE_UNKNOWN,
    is_bill_version,
    note_stage,
)

NOTES = json.load(
    open(os.path.join(os.path.dirname(__file__), "testdata", "open1351_de_notes.json"))
)  # [[note, count, kind], ...]
STATE = "Delaware"


def test_the_fixture_is_the_whole_state():
    assert sum(count for _, count, _ in NOTES) == 1594
    assert sum(count for _, count, kind in NOTES if kind == "paper") == 295


def test_every_paper_is_not_a_version_and_no_text_is_flagged():
    wrongly_kept = [
        n for n, _, kind in NOTES if kind == "paper" and is_bill_version(STATE, n)
    ]
    wrongly_flagged = [
        n for n, _, kind in NOTES if kind == "text" and not is_bill_version(STATE, n)
    ]
    assert wrongly_kept == []
    assert wrongly_flagged == []


def test_the_gate_leaves_no_unstaged_version_once_the_papers_are_set_aside():
    unstaged = sum(
        count
        for n, count, _ in NOTES
        if is_bill_version(STATE, n) and note_stage(n)[0] == STAGE_UNKNOWN
    )
    assert unstaged == 0


@pytest.mark.parametrize(
    "note",
    [
        "HA 1 to HB 114",
        "SA 2 to SB 5",
        "HA 1 to HCR 7",
        "SA 1 to SJR 3",
        "HA 1 to HS 1 for HB 12",
        "SA 3 to SS 1 for SB 9",
        "HA 1 to SS 1 for SJR 4",
        "HA 1 to HA 1 to HS 1 for HB 233",
    ],
)
def test_papers_are_not_versions(note):
    assert is_bill_version(STATE, note) is False


@pytest.mark.parametrize(
    "note",
    [
        "Bill Text",
        "HS 1 for HB 233",
        "SS 1 for SB 5",
        # near misses: the rule is whole-note shapes, nothing wider
        "HA 1",
        "HA to HB 114",
        "HA 1 to HB",
        "HA 1 to HB 114 as amended",
        "Re: HA 1 to HB 114",
        "HA 1 to HB 114 and HB 115",
        "XA 1 to HB 114",
        "HA 1 for HB 114",
    ],
)
def test_real_versions_and_near_misses_stay_versions(note):
    assert is_bill_version(STATE, note) is True


def test_the_rule_does_not_touch_another_state():
    assert is_bill_version("Idaho", "HA 1 to HB 114") is True
