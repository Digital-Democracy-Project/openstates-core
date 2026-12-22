"""OPEN-1617: Kansas's amended versions come in the legislature's order, not name order (`openstates/ddp_states/ks.py`
`version_rank`): the bill's own chamber's committee, its Committee of the Whole, the other chamber's committee, its
Committee of the Whole, then Enrolled. Real stored names and dated actions (Mac replica, 2026-12-12; the fixture holds
the actions the expected orders were read from); nothing moves for another state or for a name the rule does not read."""

import json
import pathlib

import pytest  # type: ignore

from openstates.ddp_states.ks import version_rank
from openstates.utils.version_ordering import origin_chamber, version_sort_key

KS = "Kansas"
BILLS = json.loads((pathlib.Path(__file__).parent / "testdata" / "ks_open1617_bills.json").read_text())

H_CMTE = "As Amended by House Committee"
H_COW = "{As Amended by House Committee of the Whole}"
S_CMTE = "As Amended by Senate Committee"
S_COW = "{As Amended by Senate Committee of the Whole}"

# The expected order of each bill's versions, read from its dated actions (the fixture's `actions`).
EXPECTED = {
    # House committee report 2026-02-12, House Committee of the Whole 02-18, Senate committee report 03-16
    "HB 2522": [
        "As Introduced",
        "As Amended by House Committee on Transportation",
        H_COW,
        "As Amended by Senate Committee on Transportation",
    ],
    # Senate committee 2025-01-23, Senate Committee of the Whole 02-05, House committee 04-11, House CoW 2026-03-19
    "SCR 1603": ["As Introduced", S_CMTE, S_COW, H_CMTE, H_COW],
    # House committee 2026-02-17, House CoW 02-18, Senate committee 03-18, Senate CoW 03-19
    "HB 2528": [
        "As Introduced",
        H_CMTE,
        H_COW,
        "As Amended by Senate Committee on Public Health and Welfare",
        S_COW,
        "Enrolled",
    ],
    # House committee 2026-02-17, House CoW 02-19, Senate committee 03-17
    "HB 2651": ["As Introduced", "As Amended by House Committee on Judiciary", H_COW, S_CMTE, "Enrolled"],
    # House committee 2026-02-17, House CoW 02-19, Senate committee 03-16
    "HB 2639": ["As Introduced", H_CMTE, H_COW, S_CMTE],
    # a Senate bill: Senate CoW 2025-02-11, then the House committee 03-07
    "SB 5": ["As Introduced", S_COW, "As Amended by House Committee on Elections", "Enrolled"],
    # a House bill the House sent back to committee (CoW 02-19, committee 02-26, CoW 03-03), then the Senate committee
    "HB 2054": [
        "As Introduced",
        "As Amended by House Committee on Elections",
        H_COW,
        "As Amended by Senate Committee on Federal and State Affairs",
    ],
}


def _served(bill):
    """The versions in the order api-v3 served them before this rule: by name (every amended text tied on its key)."""
    return sorted(BILLS[bill]["versions"])


def _sorted(bill, state=KS):
    origin = origin_chamber(bill)
    return sorted(_served(bill), key=lambda n: (version_sort_key(n, "", [], origin, state), n))


@pytest.mark.parametrize("bill", sorted(EXPECTED))
def test_versions_follow_the_dated_actions(bill):
    # the texts the rule orders, from the stored versions (a bill's other papers, "Bill", "Sub for", stay out of it)
    ordered = [n for n in _sorted(bill) if n in EXPECTED[bill]]
    assert ordered == EXPECTED[bill]
    assert sorted(EXPECTED[bill]) == [
        n for n in _served(bill) if n in EXPECTED[bill]
    ]  # nothing missing from the fixture


def test_hb_2522_was_served_reversed_and_is_not_now():
    # the ticket's evidence: by name (no Kansas rule) the Senate committee came before the House Committee of the Whole
    by_name = [n for n in _sorted("HB 2522", state=None) if n in EXPECTED["HB 2522"]]
    assert by_name.index("As Amended by Senate Committee on Transportation") < by_name.index(H_COW)
    assert [n for n in _sorted("HB 2522") if n in EXPECTED["HB 2522"]] == EXPECTED["HB 2522"]


def test_the_chamber_of_origin_comes_first_and_decides_it():
    # the same four names on a House bill and on a Senate bill sit in opposite orders
    names = [H_CMTE, H_COW, S_CMTE, S_COW]
    assert sorted(names, key=lambda n: version_sort_key(n, "", [], "house", KS)) == names
    assert sorted(names, key=lambda n: version_sort_key(n, "", [], "senate", KS)) == [S_CMTE, S_COW, H_CMTE, H_COW]


def test_committee_names_with_a_committee_and_further_amended_and_final_action():
    house = lambda n: version_rank(n, "house")  # noqa: E731
    assert house("As Amended by House Committee on K-12 Education Budget") == house(H_CMTE)
    assert house("As Further Amended by House Committee") > house(H_CMTE)
    assert house("As Further Amended by House Committee") < house(H_COW)
    assert house("{As Amended by House on Final Action}") > house(H_COW)
    assert house("As amended by Senate on Final Action") > house(S_COW)
    assert house("{As amended by Senate Committee of the Whole}") == house(S_COW)  # the one stored lower-case "as"


def test_every_amended_text_stays_between_introduced_and_enrolled():
    own = {"house": [H_CMTE, H_COW, "{As Amended by House on Final Action}"], "senate": [S_CMTE, S_COW]}
    other = {"house": [S_CMTE, S_COW, "{As Amended by Senate on Final Action}"], "senate": [H_CMTE, H_COW]}
    for origin in ("house", "senate"):
        names = ["As Introduced", *own[origin], *other[origin], "Enrolled"]
        keys = [version_sort_key(n, "", [], origin, KS) for n in names]
        assert keys == sorted(keys) and len(set(keys)) == len(keys)


@pytest.mark.parametrize(
    "note", ["As Introduced", "Enrolled", "Sub", "S Sub for", "H Sub for Sub", "—", "Bill", "Printer's No. PN3415"]
)
def test_other_names_are_left_to_the_shared_rule(note):
    assert version_rank(note, "house") is None and version_rank(note, "senate") is None
    assert version_sort_key(note, "", [], "house", KS) == version_sort_key(note, "", [], "house", None)


def test_a_bill_without_a_known_origin_keeps_the_shared_order():
    assert version_rank(H_COW, None) is None


def test_single_version_bills_and_other_states_are_unchanged():
    assert version_sort_key("As Introduced", "", [], "house", KS)[:4] == (0, "", 0.0, 0)
    for state in ("Missouri", "Nebraska", None):
        assert version_sort_key(S_CMTE, "", [], "house", state) == version_sort_key(S_CMTE, "", [], "senate", state)
