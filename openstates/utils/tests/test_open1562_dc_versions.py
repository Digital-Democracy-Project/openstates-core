"""OPEN-1562: the District of Columbia's "Signed Act" version has the enacted stage, for D.C. only
(openstates/ddp_states/dc.py, utils/version_ordering.py `version_stage`).

Every name below is a stored version note on the Mac replica (read 2026-12-10): 495 of D.C.'s 4,116 versions (12.0%,
against the 5.5% gate) had no stage and all 495 were "Signed Act". The order is read from the version links
(`?Id=<n>`, n rises with time): Introduction, Engrossment, Enrollment, Signed Act.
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

DC = "District of Columbia"


def test_signed_act_is_enacted():
    assert version_stage(DC, "Signed Act") == (STAGE_ENACTED, 0.0)


def test_the_note_alone_has_no_stage_so_the_rule_is_what_gives_it_one():
    assert note_stage("Signed Act")[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("note", ["Introduction", "Engrossment", "Enrollment"])
def test_the_names_that_already_had_a_stage_are_unchanged(note):
    assert version_stage(DC, note) == note_stage(note)
    assert version_stage(DC, note)[0] != STAGE_UNKNOWN


@pytest.mark.parametrize(
    "note",
    [
        "signed act",
        "SIGNED ACT",
        "Signed Act ",
        " Signed Act",
        "Signed Act 2",
        "Signed_Act",
        "Signed",
        "Act",
        "Signed Acts",
        "",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    assert version_stage(DC, note) == note_stage(note)


# Colorado has its own "Signed Act" rule (OPEN-1560, enacted too), pinned in test_open1560_co_versions.py
@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name not in (DC, "Colorado")))
def test_another_states_same_name_reads_exactly_as_before(name):
    assert version_stage(name, "Signed Act") == note_stage("Signed Act")


def test_a_dc_bill_sorts_in_the_order_the_council_printed_its_versions():
    printed = ["Introduction", "Engrossment", "Enrollment", "Signed Act"]
    assert [version_stage(DC, n)[0] for n in printed] == [
        STAGE_INTRODUCED,
        STAGE_CHAMBER_PASSAGE,
        STAGE_FINAL_PASSAGE,
        STAGE_ENACTED,
    ]
    for stored in (printed, printed[::-1], printed[2:] + printed[:2]):
        assert sorted(stored, key=lambda n: version_sort_key(n, "", [], None, DC)) == printed
