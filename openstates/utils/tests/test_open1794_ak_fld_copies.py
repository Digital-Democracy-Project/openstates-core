"""OPEN-1794: Alaska's "(fld H)" / "(fld S)" copies of a resolution read as introduced, for Alaska only
(openstates/ddp_states/ak.py `version_note_stage`, utils/version_ordering.py `version_stage`).

HCR 7, HCR 12, SCR 3 and SCR 15 each have two stored versions: the bare name ("HCR 7", the introduced text) and the
"(fld X)" copy ("HCR 7(fld H)", the same text with the chamber's note in its header). The copy had no stage (4 of the 34th
Legislature's 1,529 versions). The names file is every distinct stored Alaska version note (Mac replica, 2026-12-21, 1,529).
"""
import pathlib

import pytest  # type: ignore
from openstates.utils.version_ordering import (
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_stage,
)

AK = "Alaska"
FLD_COPIES = ["HCR 7(fld H)", "SCR 3(fld H)", "SCR 15(fld S)", "HCR 12(fld H)"]
ALL_NAMES = (pathlib.Path(__file__).parent / "data" / "open1794_ak_version_notes_34th.txt").read_text().splitlines()


@pytest.mark.parametrize("note", FLD_COPIES)
def test_the_four_copies_are_introduced(note):
    assert version_stage(AK, note) == (STAGE_INTRODUCED, 0.0)
    assert version_stage(AK, note) == version_stage(AK, note.split("(")[0])  # as its bare sibling


def test_every_stored_alaska_name_keeps_its_stage_except_the_four():
    assert len(ALL_NAMES) == len(set(ALL_NAMES)) == 1529
    changed = [n for n in ALL_NAMES if version_stage(AK, n) != note_stage(n)]
    assert sorted(changed) == sorted(FLD_COPIES)
    assert sum(1 for n in ALL_NAMES if note_stage(n)[0] == STAGE_UNKNOWN) == 4  # before
    assert sum(1 for n in ALL_NAMES if version_stage(AK, n)[0] == STAGE_UNKNOWN) == 0  # after


@pytest.mark.parametrize("name", ["Colorado", "Virginia", "New York", "Michigan", None, "Not A State"])
@pytest.mark.parametrize("note", FLD_COPIES)
def test_no_other_state_reads_the_note(name, note):
    assert version_stage(name, note)[0] == STAGE_UNKNOWN
    assert version_stage(name, note) == note_stage(note)


@pytest.mark.parametrize(
    "note",
    [
        # any other bracketed note on a bare name, or a prefixed / amended name, keeps what it had
        "HCR 7(fld)", "HCR 7(fld H)(fld H)", "HCR 7(efd fld H)", "HCR 7(STA)", "HCR 7(fld X)", "HCR 7 (fld H)",
        "HCR 7(FLD H) x", "HCR 7 am(fld H)", "CSHCR 7(fld H)", "SCS HCR 7(fld H)", "CCS HCR 7(fld H)",
        "Enrolled HCR 7(fld H)", "XCR 7(fld H)", "HCR(fld H)", "(fld H)",
    ],
)  # fmt: skip
def test_close_shapes_are_unchanged(note):
    assert version_stage(AK, note) == note_stage(note)


def test_conference_copy_keeps_its_conference_stage():
    assert version_stage(AK, "CCS HB 381(fld H)") == note_stage("CCS HB 381(fld H)")
    assert version_stage(AK, "CCS HB 381(fld H)")[0] != STAGE_INTRODUCED
