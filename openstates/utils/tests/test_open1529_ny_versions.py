"""OPEN-1529: New York's version names (a bill number, with a trailing letter for an amendment) have a stage, for New
York only (openstates/ddp_states/ny.py, utils/version_ordering.py `version_stage`).

The expected stages are what each name's link says in the Fargate probe sample (2025-2026 session, 121 versions, read
2026-12-10): a plain number links the printed bill as introduced; a letter names that amendment's PDF (A the first).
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

NY = "New York"

# real sample names
PLAIN = ["S11", "S77", "S233", "S105", "A21", "A24", "S28", "S40"]
LETTERED = {"S14A": 1.0, "S28A": 1.0, "S28B": 2.0, "S28C": 3.0, "S40C": 3.0, "S88A": 1.0, "S56B": 2.0}


@pytest.mark.parametrize("note", PLAIN)
def test_a_plain_bill_number_is_introduced(note):
    assert version_stage(NY, note) == (STAGE_INTRODUCED, 0.0)


@pytest.mark.parametrize("note,ordinal", LETTERED.items())
def test_a_trailing_letter_is_the_nth_amendment(note, ordinal):
    assert version_stage(NY, note) == (STAGE_AMENDMENT, ordinal)


@pytest.mark.parametrize(
    "note",
    [
        "s77",
        "S77a",
        " S77",
        "S77 ",
        "S 77",
        "S77AA",
        "S0",
        "S",
        "SA",
        "J123",
        "K123",
        "R123",
        "E123",
        "A21-A",
        "S77-A",
        "S77A1",
        "S7.7",
        "Amendment A",
    ],
)
def test_a_near_miss_keeps_the_stage_note_stage_gives(note):
    # the hook does not act on it: some (E123, "Amendment A") are staged by core's own rules, the rest are unstaged
    assert version_stage(NY, note) == note_stage(note)


@pytest.mark.parametrize("note", ["s77", "S77a", " S77", "S 77", "S77AA", "S0", "SA", "J123", "K123", "R123", "S77-A"])
def test_the_resolution_and_malformed_shapes_stay_unstaged(note):
    assert version_stage(NY, note)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != NY))
def test_another_states_same_names_read_exactly_as_before(name):
    for note in [*PLAIN, *LETTERED]:
        assert version_stage(name, note) == note_stage(note)


def test_a_new_york_bill_sorts_introduced_then_amendments_in_letter_order():
    stored = ["S28C", "S28", "S28B", "S28A"]
    ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, NY))
    assert ranked == ["S28", "S28A", "S28B", "S28C"]


# every distinct version note of the probe sample (2025-2026 session, 121 versions, one each): 100 plain, 21 lettered
SAMPLE_PLAIN = [
    "A21",
    "A22",
    "A23",
    "A24",
    "S11",
    "S12",
    "S13",
    "S14",
    "S15",
    "S16",
    "S17",
    "S18",
    "S19",
    "S20",
    "S21",
    "S22",
    "S23",
    "S24",
    "S25",
    "S26",
    "S27",
    "S28",
    "S29",
    "S30",
    "S31",
    "S32",
    "S33",
    "S34",
    "S35",
    "S36",
    "S37",
    "S38",
    "S39",
    "S40",
    "S41",
    "S42",
    "S43",
    "S44",
    "S45",
    "S46",
    "S47",
    "S48",
    "S49",
    "S50",
    "S51",
    "S52",
    "S53",
    "S54",
    "S55",
    "S56",
    "S57",
    "S58",
    "S59",
    "S60",
    "S61",
    "S62",
    "S63",
    "S64",
    "S65",
    "S66",
    "S67",
    "S68",
    "S69",
    "S70",
    "S71",
    "S72",
    "S73",
    "S74",
    "S75",
    "S76",
    "S77",
    "S78",
    "S79",
    "S80",
    "S81",
    "S82",
    "S83",
    "S84",
    "S85",
    "S86",
    "S87",
    "S88",
    "S89",
    "S90",
    "S91",
    "S92",
    "S93",
    "S94",
    "S95",
    "S96",
    "S97",
    "S98",
    "S99",
    "S100",
    "S101",
    "S102",
    "S103",
    "S104",
    "S105",
    "S233",
]
SAMPLE_LETTERED = [
    "S14A",
    "S15A",
    "S28A",
    "S28B",
    "S28C",
    "S36A",
    "S40A",
    "S40B",
    "S40C",
    "S49A",
    "S54A",
    "S56A",
    "S56B",
    "S68A",
    "S72A",
    "S73A",
    "S82A",
    "S82B",
    "S86A",
    "S88A",
    "S98A",
]


def test_all_121_sample_notes_get_a_stage_and_the_split_is_100_introduced_15_a_4_b_2_c():
    assert len(SAMPLE_PLAIN) + len(SAMPLE_LETTERED) == 121
    assert {version_stage(NY, n) for n in SAMPLE_PLAIN} == {(STAGE_INTRODUCED, 0.0)}
    by_ordinal = {}
    for n in SAMPLE_LETTERED:
        stage, ordinal = version_stage(NY, n)
        assert stage == STAGE_AMENDMENT
        by_ordinal[ordinal] = by_ordinal.get(ordinal, 0) + 1
    assert len(SAMPLE_PLAIN) == 100
    assert by_ordinal == {1.0: 15, 2.0: 4, 3.0: 2}
