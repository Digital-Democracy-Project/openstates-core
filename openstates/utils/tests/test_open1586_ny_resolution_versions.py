"""OPEN-1586: New York's resolution version names (J, K, R, E, C, B and a number) read as introduced, for New York only
(openstates/ddp_states/ny.py, utils/version_ordering.py `version_stage`).

Read from the stored 2025-2026 data (4,002 versions, each the only version of its resolution): J (2,321) Senate and
K (1,601) Assembly resolutions, R (50) Senate and E (19) Assembly procedural resolutions, B (5) Senate and C (6)
Assembly concurrent resolutions. The printed text of each is its introduced text; none has a trailing letter.
"""
import pytest  # type: ignore
from openstates.metadata import STATES_BY_NAME
from openstates.utils.version_ordering import (
    STAGE_AMENDMENT,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_stage,
)

NY = "New York"

# real stored names, the lowest and highest of each prefix
REAL = ["J10", "J999", "K10", "K999", "R1", "R8", "R2359", "E1", "E928", "E1626", "C9", "C1002", "B9", "B1312"]


@pytest.mark.parametrize("note", REAL)
def test_a_real_resolution_name_is_introduced(note):
    assert version_stage(NY, note) == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize("note", ["E1", "E928", "C9", "C1002"])
def test_e_and_c_no_longer_read_as_the_wrong_stage_note_stage_gave_them(note):
    assert note_stage(note)[0] != STAGE_INTRODUCED  # the generic rule read them as another stage
    assert version_stage(NY, note) == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize(
    "note",
    [
        "J123A",  # no resolution letters are stored and the Senate site has no J10A: left unstaged, not guessed
        "K10B",
        "j123",
        "k123",
        "J",
        "JK12",
        "JJ12",
        "J0",
        "J 123",
        " J123",
        "J123 ",
        "J-123",
        "J1.5",
        "J12a",
        "X123",  # other prefixes
        "D123",
        "L123",
        "Q123",
        "Z123",
        "SJ123",
        "AJ123",
        "Resolution J123",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    assert version_stage(NY, note) == note_stage(note)


@pytest.mark.parametrize("note", ["J123A", "K10B", "j123", "J", "JK12", "J0", "J 123", "J-123", "X123", "D123"])
def test_a_near_miss_without_a_generic_stage_stays_unstaged(note):
    assert version_stage(NY, note)[0] == STAGE_UNKNOWN


def test_the_bill_rules_are_unchanged():
    assert version_stage(NY, "S77") == (STAGE_INTRODUCED, 0.0)
    assert version_stage(NY, "A21") == (STAGE_INTRODUCED, 0.0)
    assert version_stage(NY, "S28B") == (STAGE_AMENDMENT, 2.0)


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != NY))
def test_another_states_same_names_read_exactly_as_before(name):
    for note in REAL:
        assert version_stage(name, note) == note_stage(note)
