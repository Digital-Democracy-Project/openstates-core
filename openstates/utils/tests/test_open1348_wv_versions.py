"""OPEN-1348: West Virginia's amendment pages and roll-call records are not versions of the bill, "Originating in Committee"
and the resolutions' "<type><n> sub<n>" have a stage (openstates/ddp_states/wv.py, utils/version_ordering.py).

testdata/open1348_wv_notes.json is every distinct West Virginia version note on the Mac replica (4,543 versions, 552
distinct notes, 2026-12-07) with its count and the kind of its link, which is not code under test: "paper" if the link is
under /legisdocs/chamber/<year>/<session>/floor_amends/ or com_amends/ (adopted amendment pages) or
/legisdocs/<year>/<session>/votes/ (roll-call records), "text" for the bill-text pages (Bill_Status/bills_text.cfm).
"""
import json
import os

import pytest  # type: ignore
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    is_bill_version,
    note_stage,
)

NOTES = json.load(
    open(os.path.join(os.path.dirname(__file__), "testdata", "open1348_wv_notes.json"))
)  # [[note, count, kind], ...]
STATE = "West Virginia"


def test_the_fixture_is_the_whole_state():
    assert sum(count for _, count, _ in NOTES) == 4543
    assert sum(count for _, count, kind in NOTES if kind == "paper") == 531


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
    unstaged = [
        n
        for n, _, _ in NOTES
        if is_bill_version(STATE, n) and note_stage(n)[0] == STAGE_UNKNOWN
    ]
    assert unstaged == []


@pytest.mark.parametrize(
    "note",
    [
        "hb4004 s fin am _1 3-12 adopted.htm",
        "sb644 sfa rucker _amendment 1 2-26 adopted.htm",
        "hbN s jud am _1 adopted.htm".replace("N", "4"),
        "hb4005 sub hfa browning 1-22 _2 adopted - copy.htm",
        "sjr9 hjud am 3-11adopted.htm",  # one stored note has no space before "adopted"
        "Motion for previous question adopted (Roll No. 244)",
        "Motion to discharge from committee adopted (Roll No. 346)",
        "Motion to table previous motion adopted (Roll No. 270)",
        "Motion to dispense the second reference adopted  (Roll No. 12)",
        "Charnock amendments adopted (Roll No. 315)",
    ],
)
def test_papers_are_not_versions(note):
    assert is_bill_version(STATE, note) is False


@pytest.mark.parametrize(
    "note",
    [
        "Introduced Version",
        "Committee Substitute",
        "Engrossed Committee Substitute",
        "Enrolled Committee Substitute",
        "Committee Substitute for the Committee Substitute",
        "Engrossed Committee Substitute for the Committee Substitute",
        "Engrossed Version",
        "Enrolled Version",
        "Originating in Committee",
        "sjr11 sub1",
        "hr13 sub1",
        "hcr2 sub 1",
        # near misses: the rule is whole-note shapes, nothing wider
        "adopted",
        "Roll No. 244",
        "hb4004 s fin am _1 3-12 adopted.html",
        "hb4004 s fin am _1 3-12 rejected.htm",
    ],
)
def test_real_versions_and_near_misses_stay_versions(note):
    assert is_bill_version(STATE, note) is True


def test_originating_in_committee_is_the_introduced_text():
    assert note_stage("Originating in Committee") == note_stage("Introduced Version")
    assert note_stage("Originating in Committee")[0] == STAGE_INTRODUCED


@pytest.mark.parametrize(
    "note, ordinal",
    [("sjr11 sub1", 1.0), ("hr13 sub1", 1.0), ("hcr2 sub 2", 2.0), ("scr9 sub1", 1.0)],
)
def test_resolution_substitutes_are_amendment_stage(note, ordinal):
    assert note_stage(note) == (STAGE_AMENDMENT, ordinal)


def test_the_rules_do_not_touch_another_state():
    assert is_bill_version("Idaho", "hb4004 s fin am _1 3-12 adopted.htm") is True
    assert (
        is_bill_version("Idaho", "Motion for previous question adopted (Roll No. 244)")
        is True
    )
