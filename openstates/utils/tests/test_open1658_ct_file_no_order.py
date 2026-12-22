"""OPEN-1658: Connecticut's "File No. <n>" versions come in file-number order, which is the order of the bill's dated
FILE NO. actions (`openstates/ddp_states/ct.py` `version_note_stage`). Real stored names, in the order they were stored
(Mac replica, 2026-12-13; the fixture holds that stored order and the dated FILE NO. actions the expected order is read
from). Before this, every File No. tied and came out in the order the database returned them: reversed on all 62 bills.
"""

import json
import pathlib
import re

import pytest  # type: ignore

from openstates.ddp_states.ct import version_note_stage
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_ENACTED,
    STAGE_INTRODUCED,
    version_sort_key,
)

CT = "Connecticut"
BILLS = json.loads((pathlib.Path(__file__).parent / "testdata" / "ct_open1658_bills.json").read_text())
FILE_NO = re.compile(r"File No\. (\d+)")


def ordered(notes, jurisdiction=CT):
    # the first four elements of the key (OPEN-1803 appends the address and the note, which settle a full tie); sorted() is
    # stable: a tie keeps the stored order, which is what the failing reversal came from
    return sorted(notes, key=lambda n: version_sort_key(n, "", [], None, jurisdiction)[:4])


def file_numbers_by_action_date(bill):
    """The File numbers in the order of the bill's dated FILE NO. actions (date, then action position)."""
    seen = []
    for action in sorted(BILLS[bill]["file_no_actions"], key=lambda a: (a["date"], a["order"])):
        m = re.search(r"FILE NO\.? ?(\d+)", action["text"], re.IGNORECASE)
        if m and m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


@pytest.mark.parametrize("bill", sorted(BILLS))
def test_file_copies_follow_the_dated_actions(bill):
    stored = BILLS[bill]["versions_as_stored"]
    result = [FILE_NO.fullmatch(n).group(1) for n in ordered(stored) if FILE_NO.fullmatch(n)]
    assert result == file_numbers_by_action_date(bill)
    assert len(result) >= 2


def test_hb_5572_serves_673_before_758():
    # FILE NO. 673 on 2026-04-16, FILE NO. 758 on 2026-05-01; stored 758 first
    assert ordered(BILLS["HB 5572"]["versions_as_stored"]) == [
        "Raised Bill",
        "GOS Joint Favorable",
        "File No. 673",
        "File No. 758",
        "Special Act No. 26-14",
    ]


def test_number_is_compared_as_a_number_not_text():
    # "727" < "84" as text; HB 5142's File No. 84 was filed first
    assert ordered(["File No. 727", "File No. 84"]) == ["File No. 84", "File No. 727"]
    assert ordered(["File No. 84", "File No. 727"]) == ["File No. 84", "File No. 727"]


def test_three_file_copies():
    assert ordered(BILLS["HB 5003"]["versions_as_stored"])[3:6] == ["File No. 400", "File No. 709", "File No. 745"]


def test_other_names_keep_their_place():
    expected = [
        "Raised Bill",
        "APP Joint Favorable Substitute",
        "LAB Joint Favorable Substitute",
        "File No. 400",
        "File No. 709",
        "File No. 745",
        "Public Act No. 26-12",
    ]
    assert ordered(BILLS["HB 5003"]["versions_as_stored"]) == expected
    # committee reports tie as before (stable, stored order), the file copies stay after them, the act stays last
    assert ordered(["File No. 1", "TRA Joint Favorable", "Raised Bill"]) == [
        "Raised Bill",
        "TRA Joint Favorable",
        "File No. 1",
    ]
    assert ordered(["Public Act No. 26-3", "File No. 999", "Committee Bill"]) == [
        "Committee Bill",
        "File No. 999",
        "Public Act No. 26-3",
    ]


def test_a_single_file_copy_keeps_its_stage():
    stage, ordinal = version_note_stage("File No. 673")
    assert stage == STAGE_AMENDMENT
    assert 0.0 < ordinal < 1.0
    assert version_note_stage("Raised Bill") == (STAGE_INTRODUCED, 0.0)
    assert version_note_stage("Special Act No. 26-14") == (STAGE_ENACTED, 0.0)
    assert version_note_stage("File No. 673 and more") is None


def test_ordinal_stays_after_the_committee_reports_for_any_file_number():
    assert version_note_stage("File No. 1")[1] > version_note_stage("TRA Joint Favorable")[1]


def test_no_other_state_moves():
    # the same names under another state keep note_stage's tie: stored order wins
    assert ordered(["File No. 758", "File No. 673"], "Kansas") == ["File No. 758", "File No. 673"]
