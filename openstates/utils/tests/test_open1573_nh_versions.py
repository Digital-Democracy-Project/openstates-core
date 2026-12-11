"""OPEN-1573: New Hampshire's "Version adopted by both bodies" version has the final-passage stage, for New Hampshire
only (openstates/ddp_states/nh.py, utils/version_ordering.py `version_stage`).

Every name below is a stored version note on the Mac replica (read 2026-12-11): 320 of New Hampshire's 2,343 versions
(13.7%, against the 5.5% gate) had no stage and all 320 were "Version adopted by both bodies". The order is read from the
version links (`pdf.aspx?id=<N>`, N rises with time): Introduced, As Amended by the House / Senate, Version adopted by
both bodies, CHAPTERED FINAL VERSION, in every pair of notes on a bill.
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

NH = "New Hampshire"
ADOPTED = "Version adopted by both bodies"

# every other stored New Hampshire note (replica count) with the stage it had before this change
OTHERS = {
    "Introduced": (STAGE_INTRODUCED, 0.0),  # 1,155
    "CHAPTERED FINAL VERSION": (STAGE_ENACTED, 0.0),  # 300
    "As Amended by the House": (1, 0.0),  # 284
    "As Amended by the Senate": (1, 0.0),  # 260
    "As Amended by the House (2nd)": (1, 0.0),  # 14
    "As Amended by the Senate (2nd)": (1, 0.0),  # 10
}


def test_adopted_by_both_bodies_is_final_passage():
    assert version_stage(NH, ADOPTED) == (STAGE_FINAL_PASSAGE, 0.0)


def test_the_note_alone_has_no_stage_so_the_rule_is_what_gives_it_one():
    assert note_stage(ADOPTED)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("note,before", OTHERS.items())
def test_every_other_new_hampshire_note_keeps_its_stage(note, before):
    assert note_stage(note) == before
    assert version_stage(NH, note) == before


def test_amended_notes_are_the_amendment_stage():
    assert OTHERS["As Amended by the House"][0] == STAGE_AMENDMENT


@pytest.mark.parametrize(
    "note",
    [
        "version adopted by both bodies",
        "VERSION ADOPTED BY BOTH BODIES",
        ADOPTED + " ",
        " " + ADOPTED,
        ADOPTED + " (2nd)",
        "Version adopted by the House",
        "Version adopted by both bodies as amended",
        "Adopted by both bodies",
        "Version adopted",
        "",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    assert version_stage(NH, note) == note_stage(note)


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != NH))
def test_another_states_same_name_reads_exactly_as_before(name):
    assert version_stage(name, ADOPTED) == note_stage(ADOPTED)


def test_a_new_hampshire_bill_sorts_in_the_order_the_general_court_printed_its_versions():
    printed = ["Introduced", "As Amended by the House", "As Amended by the Senate", ADOPTED, "CHAPTERED FINAL VERSION"]
    assert [version_stage(NH, n)[0] for n in printed] == [
        STAGE_INTRODUCED,
        STAGE_AMENDMENT,
        STAGE_AMENDMENT,
        STAGE_FINAL_PASSAGE,
        STAGE_ENACTED,
    ]
    for stored in (printed, printed[::-1], printed[2:] + printed[:2]):
        ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, NH))
        assert ranked[0] == "Introduced" and ranked[-2:] == [ADOPTED, "CHAPTERED FINAL VERSION"]
