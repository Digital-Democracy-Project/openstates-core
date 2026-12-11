"""OPEN-1535: New Jersey's reprint names ("Reprint SBA 6/28/26 1R") have the amendment stage, ordered by the reprint
number, for New Jersey only (openstates/ddp_states/nj.py, utils/version_ordering.py `version_stage`).

Every name below is a stored version note on the Mac replica (read 2026-12-10): 625 of New Jersey's 12,417 versions
(5.03%, a 0.5 point margin to the 5.5% gate) had no stage and all 625 were this family.
"""
import pytest  # type: ignore
from openstates.metadata import STATES_BY_NAME
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

NJ = "New Jersey"

REPRINTS = {
    "Reprint SBA 6/28/26 1R": 1.0,  # 15 stored
    "Reprint SBA 6/24/26 1R": 1.0,
    "Reprint SBA 6/28/26 2R": 2.0,
    "Reprint ABU 6/28/26 2R": 2.0,
    "Reprint ABU 6/28/26 3R": 3.0,
    "Reprint STR 5/11/26 1R": 1.0,
    "Reprint SHH 12/3/26 1R": 1.0,
    "Reprint Senate 5/28/26 2R": 2.0,  # a whole house's reprint
    "Reprint Assembly 9/24/26 2R": 2.0,
    "Reprint Senate 6/18/26 4R": 4.0,
    "Reprint 6/4/26 1R": 1.0,  # no committee word (2 stored)
}


@pytest.mark.parametrize("note,ordinal", REPRINTS.items())
def test_a_reprint_is_the_nth_amendment(note, ordinal):
    assert version_stage(NJ, note) == (STAGE_AMENDMENT, ordinal)


def test_the_note_alone_has_no_stage_so_the_rule_is_what_gives_it_one():
    assert all(note_stage(note)[0] == STAGE_UNKNOWN for note in REPRINTS)


@pytest.mark.parametrize(
    "note",
    [
        "Reprint SMV 5/21/26",  # no R number (stored, 2)
        "Reprint SHI 12/7/26",
        "Reprint Assembly 6/30/26 1R SCS",  # trailing words (stored, 1)
        "Reprint SBA 6/28/26 0R",
        "Reprint SBA 6/28/26 1r",
        "reprint SBA 6/28/26 1R",
        "Reprint SBA 6/28/26 1R ",
        " Reprint SBA 6/28/26 1R",
        "Reprint SBA SBB 6/28/26 1R",
        "Reprint SBA 6/28/2026 1R",
        "Reprint SBA 6-28-26 1R",
        "Reprint",
        "Reprint 1R",
        "Reprinted SBA 6/28/26 1R",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    assert version_stage(NJ, note) == note_stage(note)


@pytest.mark.parametrize(
    "note,expected",
    [
        # the substitutes carry their own stage from core's rules; the new rule does not touch them
        ("Reprint of Substitute SBA 6/24/26 1R SCS S2566", (1, 2566.0)),
        ("Senate Committee Substitute SCM 3/16/26 SCS S1197", (1, 1197.0)),
    ],
)
def test_the_substitutes_keep_their_existing_stage(note, expected):
    assert version_stage(NJ, note) == expected


def test_the_introduced_version_is_unchanged():
    assert version_stage(NJ, "Introduced Version") == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != NJ))
def test_another_states_same_names_read_exactly_as_before(name):
    for note in REPRINTS:
        assert version_stage(name, note) == note_stage(note)


def test_a_new_jersey_bill_sorts_introduced_then_reprints_in_reprint_order():
    stored = ["Reprint SBA 6/28/26 2R", "Reprint ABU 6/24/26 1R", "Introduced Version", "Reprint SBA 6/30/26 3R"]
    ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, NJ))
    assert ranked == ["Introduced Version", "Reprint ABU 6/24/26 1R", "Reprint SBA 6/28/26 2R", "Reprint SBA 6/30/26 3R"]
