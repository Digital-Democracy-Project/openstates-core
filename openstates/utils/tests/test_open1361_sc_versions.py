"""OPEN-1361: South Carolina's dated printings get their stage from the heading the page prints."""

from types import SimpleNamespace

import pytest

from openstates.ddp_states import sc
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_CHAMBER_PASSAGE,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

SC = "South Carolina"

# Openings of real papers (scstatehouse.gov prever pages, Mac replica 2026-12-07), the page's whitespace kept as stored.
FIRST_PRINTING = "\n\n \n\nA bill\n\n \n\nTO AMEND ACT 843 OF 1952, AS AMENDED, RELATING TO THE LEE COUNTY BOARD OF EDUCATION\n\n"
COMMITTEE_REPORT = (
    "Indicates Matter Stricken\nIndicates New Matter\n\nCommittee Report\n\nMay 6, 2026\n\n \n\nH. 5653\n\n \n\n"
    "Introduced by Rep. Scott\n\n \n\nRead the first time May 5, 2026\n\n________\n\nA bill\n\nTO AMEND ACT 843 OF 1952"
)
INTRODUCED_HEADING = (
    "Indicates Matter Stricken\nIndicates New Matter\n\nIntroduced\n\nMay 12, 2026\n\n \n\nH. 5653\n\n \n\n"
    "Introduced by Rep. Scott\n\n________\n\nA bill\n\nTO AMEND ACT 843 OF 1952"
)


def opening(heading: str, bill: str = "H. 3949") -> str:
    return (
        f"\n\nIndicates Matter Stricken\nIndicates New Matter\n\n{heading}\n\nMay 1, 2025\n\n \n\n{bill}\n\n \n\n"
        "Introduced by Reps. King, Duncan and Garvin\n\nRead the first time May 1, 2025\n\n________\n\nA bill\n\nTO AMEND"
    )


@pytest.mark.parametrize(
    "text, stage",
    [
        (FIRST_PRINTING, STAGE_INTRODUCED),
        ("A house RESOLUTION TO RECOGNIZE AND HONOR THE FIRST-GRADE CLASS", STAGE_INTRODUCED),
        ("A JOINT RESOLUTION TO APPROVE REGULATIONS OF THE Clemson University", STAGE_INTRODUCED),
        (COMMITTEE_REPORT, STAGE_AMENDMENT),
        (INTRODUCED_HEADING, STAGE_INTRODUCED),
        (opening("Introduced and Adopted", "S. 646"), STAGE_INTRODUCED),
        (opening("Amended"), STAGE_AMENDMENT),
        (opening("Committee Amendment Adopted"), STAGE_AMENDMENT),
        (opening("Committee Amendment Adopted and Amended"), STAGE_AMENDMENT),
        (opening("Amended - Not Printed Bill for the House Amt. No. 1"), STAGE_AMENDMENT),
        (opening("House Amendments Amended Returned To House", "S. 210"), STAGE_AMENDMENT),
        (opening("Polled Out Of Committee Majority Favorable"), STAGE_AMENDMENT),
        (opening("Recalled", "H. 5107"), STAGE_AMENDMENT),
        (opening("As Passed By The Senate"), STAGE_CHAMBER_PASSAGE),
        (opening("As Adopted By The Senate"), STAGE_CHAMBER_PASSAGE),
        (opening("Conference Report Adopted - Not Printed"), STAGE_CHAMBER_PASSAGE),
        (opening("House RECEDED FROM ITS Amendment", "S. 210"), STAGE_CHAMBER_PASSAGE),
    ],
)
def test_the_printed_heading_gives_the_stage(text, stage):
    assert version_stage(SC, "04/16/2026", text)[0] == stage


def test_a_cover_sheet_has_no_stage():
    cover = "DRAFT PREPARED BY LEGISLATIVE COUNCIL For: Rep. Garvin Attorney: Beeson Drafting Assistant: Rushton Date: April 2"
    assert version_stage(SC, "04/16/2026", cover)[0] == STAGE_UNKNOWN


def test_amended_inside_the_bill_text_is_not_a_heading():
    # every amending bill prints "is amended by adding"; only the opening is read
    body_only = "Some cover line\n\nSECTION 1. Section 12-37-160 of the S.C. Code is amended by adding Amended text"
    assert version_stage(SC, "04/16/2026", body_only)[0] == STAGE_UNKNOWN


def test_no_text_keeps_the_notes_stage():
    assert version_stage(SC, "04/16/2026", None) == note_stage("04/16/2026")
    assert version_stage(SC, "04/16/2026", None)[0] == STAGE_UNKNOWN


def test_the_filed_version_is_not_read_from_its_text():
    assert version_stage(SC, "Filed", COMMITTEE_REPORT) == note_stage("Filed")
    assert version_stage(SC, "Filed", COMMITTEE_REPORT)[0] == STAGE_INTRODUCED


def test_other_states_ignore_the_text():
    # the same dated note and a Committee Report heading: only South Carolina reads the page
    for name in ("Texas", "Iowa", "Nevada", "Alabama", None):
        assert version_stage(name, "04/16/2026", COMMITTEE_REPORT)[0] == STAGE_UNKNOWN
    assert version_stage("Texas", "Committee Report", COMMITTEE_REPORT) == note_stage("Committee Report")


def test_note_date_reads_the_note_and_pads_one_digit_dates():
    assert sc.note_date("04/16/2026") == "2026-04-16"
    assert sc.note_date("12/10/2025-A") == "2025-12-10"
    assert sc.note_date("3/5/2026") == "2026-03-05"
    assert sc.note_date("Filed") == "9999-12-31"  # after every printing
    assert sc.note_date("Committee Report") is None


def _doc(i, note, text):
    return SimpleNamespace(
        id=i,
        version_note=note,
        version_date="",
        source_url=f"https://www.scstatehouse.gov/sess126_2025-2026/prever/5653_{i}.htm",
        media_type="text/html",
        raw_text=text,
        is_error=False,
        diff_from_previous_version=None,
    )


# H 5653 as stored: four printings (the second of 05/06 carrying the "-A" note) and "Filed", whose text is the bill's
# latest, i.e. the last printing's.
H5653 = [
    ("05/05/2026", FIRST_PRINTING),
    ("05/06/2026", COMMITTEE_REPORT),
    ("05/06/2026-A", COMMITTEE_REPORT + " second"),
    ("05/12/2026", INTRODUCED_HEADING),
    ("Filed", INTRODUCED_HEADING),
]


def _baselines(pairs, identifier):
    from openstates.cli.text_extract import recomputed_diffs_for_documents

    docs = [_doc(i, n, t) for i, (n, t) in enumerate(pairs, start=1)]
    result = recomputed_diffs_for_documents(docs, jurisdiction_name=SC, is_bill=True, bill_identifier=identifier)
    new = {d.version_note: diff for d, diff in result["changed"]}
    return {d.version_note: b.version_note if b else None for d, b in result["baselines"]}, new


def test_a_bills_printings_sort_by_date_with_filed_last_whatever_the_stored_order():
    import itertools

    expected = [n for n, _ in H5653]
    for perm in itertools.permutations(H5653):
        ranked = sorted(perm, key=lambda nt: version_sort_key(nt[0], "", [], None, SC, nt[1]))
        assert [n for n, _ in ranked] == expected


def test_recompute_the_first_printing_has_no_baseline_each_later_one_follows_and_filed_follows_the_last():
    baseline_of, new = _baselines(list(reversed(H5653)), "H 5653")
    assert baseline_of == {
        "05/05/2026": None,
        "05/06/2026": "05/05/2026",
        "05/06/2026-A": "05/06/2026",
        "05/12/2026": "05/06/2026-A",
        "Filed": "05/12/2026",
    }
    assert not new.get("Filed")  # Filed equals the last printing: no change


def test_a_one_printing_bill_filed_compares_with_it_and_shows_no_change():
    baseline_of, new = _baselines([("Filed", FIRST_PRINTING), ("01/28/2026", FIRST_PRINTING)], "S 848")
    assert baseline_of == {"01/28/2026": None, "Filed": "01/28/2026"}
    assert not new.get("Filed")


def test_filed_text_that_differs_from_the_last_printing_shows_the_change():
    # S 184 shape: the last printing is an older text than the stored Filed (the bill's latest)
    baseline_of, new = _baselines(
        [("Filed", COMMITTEE_REPORT + "\nnew line"), ("01/14/2025", FIRST_PRINTING), ("02/26/2025", COMMITTEE_REPORT)],
        "S 184",
    )
    assert baseline_of == {"01/14/2025": None, "02/26/2025": "01/14/2025", "Filed": "02/26/2025"}
    assert "new line" in new["Filed"]


def test_recompute_leaves_a_printing_with_no_readable_heading_out_of_the_lineage():
    cover = "DRAFT PREPARED BY LEGISLATIVE COUNCIL For: Rep. Garvin Attorney: Beeson"
    baseline_of, _ = _baselines([("Filed", FIRST_PRINTING), ("04/01/2026", cover), ("04/02/2026", FIRST_PRINTING)], "H 1")
    assert baseline_of == {"04/01/2026": None, "04/02/2026": None, "Filed": "04/02/2026"}
