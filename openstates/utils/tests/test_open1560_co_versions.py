"""OPEN-1560: Colorado's version names (Revised, Rerevised, Final Act, Resolution/Memorial, Signed Act) have a stage, for
Colorado only (openstates/ddp_states/co.py, utils/version_ordering.py `version_stage`).

Every name below is a stored version note on the Mac replica (read 2026-12-11): 1,971 of Colorado's 3,712 versions
(53.1%, against the 5.5% gate) had no stage and all 1,971 were these five names. The order is read from the version
links (`bill_files/<N>/download`, N rises with time): Introduced, Engrossed, Reengrossed, Revised, Rerevised, Final Act,
Signed Act, in every pair of notes on a bill.
"""
import pytest  # type: ignore
from openstates.metadata import STATES_BY_NAME
from openstates.utils.version_ordering import (
    STAGE_CHAMBER_PASSAGE,
    STAGE_ENACTED,
    STAGE_FINAL_PASSAGE,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

CO = "Colorado"

NEW = {
    "Revised": (STAGE_CHAMBER_PASSAGE, 1.0),  # 502 stored
    "Rerevised": (STAGE_CHAMBER_PASSAGE, 2.0),  # 446
    "Final Act": (STAGE_FINAL_PASSAGE, 0.0),  # 442
    "Resolution/Memorial": (STAGE_FINAL_PASSAGE, 0.0),  # 69
    "Signed Act": (STAGE_ENACTED, 0.0),  # 512
}


@pytest.mark.parametrize("note,expected", NEW.items())
def test_each_colorado_name_has_its_stage(note, expected):
    assert version_stage(CO, note) == expected


def test_the_note_alone_has_no_stage_so_the_rule_is_what_gives_it_one():
    assert all(note_stage(note)[0] == STAGE_UNKNOWN for note in NEW)


@pytest.mark.parametrize(
    "note,expected",
    [  # the names core's own rules already stage keep exactly that
        ("Introduced", (STAGE_INTRODUCED, 0.0)),
        ("Engrossed", (STAGE_CHAMBER_PASSAGE, 0.0)),
        ("Reengrossed", (STAGE_CHAMBER_PASSAGE, 0.0)),
        ("Engrossed (2)", (STAGE_CHAMBER_PASSAGE, 0.0)),
    ],
)
def test_the_names_that_already_had_a_stage_are_unchanged(note, expected):
    assert version_stage(CO, note) == expected == note_stage(note)


@pytest.mark.parametrize(
    "note",
    [
        "revised",
        "REVISED",
        "Revised ",
        " Revised",
        "Revised 2",
        "Re-revised",
        "Rerevised (2)",
        "Final act",
        "Signed",
        "Signed Act 2",
        "Act",
        "Resolution",
        "Memorial",
        "",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    assert version_stage(CO, note) == note_stage(note)


# the District of Columbia also stages "Signed Act" (OPEN-1562), pinned in test_open1562_dc_versions.py
@pytest.mark.parametrize(
    "name", sorted(s.name for s in STATES_BY_NAME.values() if s.name not in (CO, "District of Columbia"))
)
def test_another_states_same_names_read_exactly_as_before(name):
    for note in NEW:
        assert version_stage(name, note) == note_stage(note)


def test_a_colorado_bill_sorts_in_the_order_the_legislature_printed_its_versions():
    printed = ["Introduced", "Engrossed", "Reengrossed", "Revised", "Rerevised", "Final Act", "Signed Act"]
    for stored in (printed, printed[::-1], printed[3:] + printed[:3]):
        ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, CO))
        # Engrossed and Reengrossed tie (core's rule, unchanged), so compare the stage chain, not the exact list
        assert [n for n in ranked if n not in ("Engrossed", "Reengrossed")] == [
            n for n in printed if n not in ("Engrossed", "Reengrossed")
        ]
        assert set(ranked[1:3]) == {"Engrossed", "Reengrossed"}


def test_a_colorado_resolution_sorts_adopted_text_before_the_signed_act():
    stored = ["Signed Act", "Resolution/Memorial", "Revised", "Engrossed", "Introduced"]
    ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, CO))
    assert ranked == ["Introduced", "Engrossed", "Revised", "Resolution/Memorial", "Signed Act"]
