"""OPEN-1514: Indiana's committee-report version names have a stage, for Indiana only (openstates/ddp_states/in.py,
utils/version_ordering.py `version_stage`).

The names and counts are stored Indiana version notes from the Mac replica (124th General Assembly, 1,654 versions,
scraped 2026-12-10). The expected stage of each name is what the legislature's own print says (the committee report
between the introduced and engrossed prints), not code under test.
"""
import pytest  # type: ignore
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_CHAMBER_PASSAGE,
    STAGE_FINAL_PASSAGE,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

# The 405 stored names that had no stage, with their counts.
COMMITTEE_REPORTS = {
    "Senate Bill (S)": 103,
    "House Bill (S)": 103,
    "House Bill (H)": 92,
    "Senate Bill (H)": 84,
    "House Resolution (H)": 6,
    "House Resolution (S)": 6,
    "Senate Resolution (S)": 6,
    "Senate Resolution (H)": 5,
}

# Stored names that already had a stage.
ALREADY_STAGED = {
    "Introduced House Bill (H)": STAGE_INTRODUCED,
    "Introduced Senate Bill (S)": STAGE_INTRODUCED,
    "Introduced Senate Resolution (S)": STAGE_INTRODUCED,
    "Introduced House Resolution (H)": STAGE_INTRODUCED,
    "Engrossed Senate Bill (H)": STAGE_CHAMBER_PASSAGE,
    "Engrossed House Bill (S)": STAGE_CHAMBER_PASSAGE,
    "Enrolled House Bill (H)": STAGE_FINAL_PASSAGE,
    "Enrolled Senate Resolution (S)": STAGE_FINAL_PASSAGE,
}


def test_the_stored_names_add_up_to_the_405_that_had_no_stage():
    assert sum(COMMITTEE_REPORTS.values()) == 405


@pytest.mark.parametrize("note", COMMITTEE_REPORTS)
def test_committee_report_name_is_an_amendment_stage_text_in_indiana(note):
    assert version_stage("Indiana", note)[0] == STAGE_AMENDMENT


@pytest.mark.parametrize("note", COMMITTEE_REPORTS)
@pytest.mark.parametrize("jurisdiction", ["Wisconsin", "Alaska", "Michigan", None])
def test_the_same_name_in_another_jurisdiction_keeps_no_stage(note, jurisdiction):
    assert note_stage(note)[0] == STAGE_UNKNOWN
    assert version_stage(jurisdiction, note)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("note,stage", ALREADY_STAGED.items())
def test_named_stage_names_keep_their_stage(note, stage):
    assert version_stage("Indiana", note)[0] == stage


@pytest.mark.parametrize(
    "note",
    [
        "house bill (h)",
        " House Bill (H)",
        "House Bill",
        "House Bill (X)",
        "House Bill (H) 2",
        "House Concurrent Resolution (H)",
        "Bill (H)",
        "Fiscal Note",
    ],
)
def test_only_the_eight_exact_names_are_read(note):
    assert version_stage("Indiana", note)[0] == STAGE_UNKNOWN


def test_a_committee_report_sorts_between_the_introduced_and_the_engrossed_text():
    keys = [
        version_sort_key(note, None, jurisdiction_name="Indiana")
        for note in ("Engrossed House Bill (S)", "House Bill (H)", "Introduced House Bill (H)")
    ]
    assert sorted(keys) == [keys[2], keys[1], keys[0]]
