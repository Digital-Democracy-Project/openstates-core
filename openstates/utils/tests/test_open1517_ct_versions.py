"""OPEN-1517: Connecticut's own version names have a stage, for Connecticut only (openstates/ddp_states/ct.py,
utils/version_ordering.py `version_stage`).

The names are stored Connecticut version notes from the Mac replica (the 2026 session, 3,099 versions, read 2026-12-10;
2,565 had no stage). Each name's expected stage is what its link says (file revision R00 = first text, R01+ = a
committee's later text, /FC/ = file copy, /ACT/ = act), not code under test.
"""
import pytest  # type: ignore
from openstates.metadata import STATES_BY_NAME
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_ENACTED,
    STAGE_FINAL_PASSAGE,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

CT = "Connecticut"

# stored name -> (stage, ordinal) it must have, with the number of stored versions of that name
INTRODUCED = {
    "Raised Bill": 752,
    "Proposed Bill": 324,
    "Governor's Bill": 28,
    "New Bill": 3,
    "House Joint Resolution": 30,
    "Senate Joint Resolution": 28,
    "House Resolution": 9,
    "Senate Resolution": 7,
    "House Constitutional Resolution": 1,
    "Senate Constitutional Resolution": 2,
    "Joint Convention Resolution": 2,
    "House Joint Nomination": 47,
    "Senate Joint Nomination": 40,
    "House Nomination": 5,
    "Senate Nomination": 5,
}
COMMITTEE_REPORTS = [
    "APP Joint Favorable",
    "JUD Joint Favorable",
    "HS Joint Favorable",
    "PD Joint Favorable",
    "GAE Joint Favorable",
    "ED Joint Favorable Change of Reference",
    "GOS Joint Favorable Resolution",
    "APP House Favorable Resolution",
    "APP Senate Favorable Resolution",
    "Committee Bill",
]
FILE_COPIES = ["File No. 1", "File No. 278", "File No. 761"]
SPECIAL_ACTS = ["Special Act No. 26-1", "Special Act No. 26-34"]

# stored names that already had a stage and keep it
ALREADY_STAGED = {
    "JUD Joint Favorable Substitute": (STAGE_AMENDMENT, 0.0),
    "ED Joint Favorable Substitute Change of Reference": (STAGE_AMENDMENT, 0.0),
    "JUD Joint Favorable Substitute Resolution": (STAGE_AMENDMENT, 0.0),
    "Public Act No. 26-75": (STAGE_ENACTED, 75.0),
}


def test_the_introduced_names_have_the_stored_counts():
    assert sum(INTRODUCED.values()) == 1283  # 1,255 unstaged + the 28 Governor's Bills that read as final passage


@pytest.mark.parametrize("note", INTRODUCED)
def test_first_texts_are_introduced(note):
    assert version_stage(CT, note) == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize("note", COMMITTEE_REPORTS)
def test_committee_reports_are_amendment_stage(note):
    assert version_stage(CT, note) == (STAGE_AMENDMENT, 0.0)


@pytest.mark.parametrize("note", FILE_COPIES)
def test_file_copies_are_amendment_stage_after_the_committee_report(note):
    stage, ordinal = version_stage(CT, note)  # OPEN-1658: the ordinal also carries the file number
    assert stage == STAGE_AMENDMENT and ordinal > 0.0


@pytest.mark.parametrize("note", SPECIAL_ACTS)
def test_special_acts_are_enacted(note):
    assert version_stage(CT, note) == (STAGE_ENACTED, 0.0)


@pytest.mark.parametrize("note,expected", ALREADY_STAGED.items())
def test_names_that_had_a_stage_keep_it(note, expected):
    assert version_stage(CT, note) == expected == note_stage(note)


def test_governors_bill_is_no_longer_read_as_final_passage():
    assert note_stage("Governor's Bill")[0] == STAGE_FINAL_PASSAGE  # core's "governor" rule: the wrong stage for CT
    assert version_stage(CT, "Governor's Bill")[0] == STAGE_INTRODUCED


@pytest.mark.parametrize(
    "note",
    [
        "raised bill",
        " Raised Bill",
        "Raised Bill ",
        "Raised Bill 2",
        "Joint Favorable",
        "A Joint Favorable",
        "ABCDE Joint Favorable",
        "jud Joint Favorable",
        "JUD Joint Unfavorable",
        "JUD Joint Favorable Draft",
        "JUD House Favorable",
        "Committee Bill 2",
        "File No.",
        "File No. 12a",
        "File No. -1",
        "Special Act No. 26",
        "Special Act 26-1",
        "House Joint Resolution 1",
        "House Concurrent Resolution",
        "House Constitutional Nomination",
        "Senate Joint Convention Resolution",
        "Fiscal Note",
        "R01",
    ],
)
def test_an_unknown_name_stays_unstaged(note):
    assert version_stage(CT, note)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != CT))
def test_another_states_same_names_read_exactly_as_before(name):
    for note in [*INTRODUCED, *COMMITTEE_REPORTS, *FILE_COPIES, *SPECIAL_ACTS, *ALREADY_STAGED]:
        assert version_stage(name, note) == note_stage(note)


def test_a_connecticut_bill_sorts_first_text_then_committee_report_then_file_copy_then_act():
    stored = ["Public Act No. 26-5", "File No. 9", "JUD Joint Favorable", "Raised Bill"]
    ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, CT))
    assert ranked == ["Raised Bill", "JUD Joint Favorable", "File No. 9", "Public Act No. 26-5"]


def test_a_governors_bill_sorts_before_its_committee_report():
    ranked = sorted(["JUD Joint Favorable", "Governor's Bill"], key=lambda n: version_sort_key(n, "", [], None, CT))
    assert ranked == ["Governor's Bill", "JUD Joint Favorable"]
