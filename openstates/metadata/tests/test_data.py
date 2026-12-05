# type: ignore
import re

from ..data import STATES_AND_TERRITORIES
from ..data.states import NC, ND, ME, VT


def test_basics() -> None:
    unicam_count = 0
    bicam_count = 0
    for state in STATES_AND_TERRITORIES:
        if state.unicameral:
            unicam_count += 1
            assert state.legislature
            assert not state.lower
            assert not state.upper
        else:
            bicam_count += 1
            assert not state.legislature
            assert state.lower
            assert state.upper
    assert unicam_count == 4
    assert bicam_count == 52


def test_district_numbers() -> None:
    for state in STATES_AND_TERRITORIES:
        if state.unicameral:
            assert state.legislature.num_seats == sum(
                d.num_seats for d in state.legislature.districts
            )
            assert state.legislature.num_seats > 0
        else:
            assert state.upper.num_seats == sum(
                d.num_seats for d in state.upper.districts
            )
            assert state.lower.num_seats == sum(
                d.num_seats for d in state.lower.districts
            )
            assert state.lower.num_seats > state.upper.num_seats > 8


def test_simple_numbered_districts() -> None:
    assert NC.lower.districts[0].name == "1"
    assert NC.lower.districts[0].num_seats == 1
    assert NC.lower.districts[-1].name == "120"
    assert NC.lower.districts[0].num_seats == 1


def test_everything_has_division_id() -> None:
    for state in STATES_AND_TERRITORIES:
        if state.unicameral:
            for d in state.legislature.districts:
                assert d.num_seats
                assert d.division_id.startswith(state.division_id)
        elif state.abbr == "US":
            for d in state.lower.districts:
                assert d.num_seats == 1
                assert re.match(
                    r"ocd-division/country:us/(district:dc|territory:(pr|as|mp|gu|vi)|state:\w\w/cd:)",
                    d.division_id,
                )
            for d in state.upper.districts:
                assert d.num_seats == 2
                assert re.match(r"ocd-division/country:us/state:\w\w$", d.division_id)
        else:
            for d in state.lower.districts:
                assert d.num_seats
                assert d.division_id.startswith(f"{state.division_id}/sldl:")
            for d in state.upper.districts:
                assert d.num_seats
                if d.name == "At-Large":
                    assert d.division_id == state.division_id
                else:
                    assert d.division_id.startswith(f"{state.division_id}/sldu:")


def test_everything_has_organization_id() -> None:
    for state in STATES_AND_TERRITORIES:
        if state.unicameral:
            assert len(state.legislature.organization_id) == 53
        else:
            assert len(state.lower.organization_id) == 53
            assert len(state.upper.organization_id) == 53


def test_legacy_ids() -> None:
    assert not NC.legacy_districts
    assert len(VT.legacy_districts) == 88


def test_nd_2022_subdistricts_are_legacy_only() -> None:
    legacy = {d.name for d in ND.legacy_districts if d.chamber_type == "lower"}
    assert {"9A", "9B"} <= legacy
    current = {d.name: d.num_seats for d in ND.lower.districts}
    assert "9A" not in current and "9B" not in current
    assert current["9"] == 2
    assert current["4A"] == 1 and current["4B"] == 1


def test_me_house_has_four_tribal_seats() -> None:
    # Maine's House has 151 numbered districts plus four Tribal Representative seats
    # (legislature.maine.gov roster, 155 rows), one each for these nations.
    lower = {d.name: d for d in ME.lower.districts}
    assert ME.lower.num_seats == 155 == len(lower)
    tribal = {
        "Passamaquoddy Tribe": "passamaquoddy-tribe",
        "Houlton Band of Maliseet Indians": "houlton-band",
        "Mi'kmaq Nation": "mikmaq-nation",
        "Penobscot Nation": "penobscot-nation",
    }
    for name, slug in tribal.items():
        assert lower[name].num_seats == 1
        assert lower[name].division_id == f"ocd-division/country:us/state:me/sldl:{slug}"
    assert len([n for n in lower if n.isdigit()]) == 151
