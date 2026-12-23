"""
OPEN-1810: North Dakota and United States versions that tied on every part of `version_sort_key` are ordered by a rule in
the state's own file (`ddp_states/nd.py`, `ddp_states/us.py`, `version_rank`), so a bill's latest version never depends on
database row order.

The fixture `fixtures/open1810_nd_us_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every North Dakota and United States bill that had two versions tied on the whole key on core main (0925dc79),
    plus up to 150 more of each state that hold a note one of the rules names (classifiable versions only, no paper the
    archive flags as not a version). `row` = the database's physical row order, `old` = the key core main gave.
  * `other`: one version of every note shape of every jurisdiction outside the other tie-rule states and these two, with
    the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import nd, us
from openstates.utils.version_ordering import (
    STAGE_CHAMBER_PASSAGE,
    note_stage,
    origin_chamber,
    version_sort_key,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1810_nd_us_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), bill["state"])


def _tied_top(bill, key):
    keys = [key(bill, v) for v in bill["versions"]]
    return keys.count(max(keys)) > 1


def _order(bill):
    return [v["note"] for v in sorted(bill["versions"], key=lambda v: _key(bill, v))]


def _bills(state, ident):
    return [b for b in BILLS if b["state"] == state and b["bill"] == ident]


def test_version_rank_units():
    assert nd.version_rank("FIRST ENGROSSMENT with House Amendments", None) == (STAGE_CHAMBER_PASSAGE, 1.1)
    assert nd.version_rank("FIRST ENGROSSMENT with Senate Amendments", "upper") == (STAGE_CHAMBER_PASSAGE, 1.1)
    assert nd.version_rank("SECOND ENGROSSMENT with Senate Amendments", None) == (STAGE_CHAMBER_PASSAGE, 2.1)
    assert nd.version_rank("FOURTH ENGROSSMENT with House Amendments", None) == (STAGE_CHAMBER_PASSAGE, 4.1)
    for note in ("FIRST ENGROSSMENT with Conference Committee Amendments", "FIRST ENGROSSMENT", "SECOND ENGROSSMENT", "INTRODUCED", "Enrollment", "FIRST ENGROSSMENT with Amendments"):
        assert nd.version_rank(note, None) is None, note
    assert us.version_rank("Considered and Passed Senate", None) == (STAGE_CHAMBER_PASSAGE, -0.5)
    assert us.version_rank("Agreed to Senate", None) == (STAGE_CHAMBER_PASSAGE, -0.5)
    for note in (
        "Engrossed in Senate",
        "Considered and Passed House",
        "Agreed to House",
        "Received in Senate",
        "Engrossed in House",
        "Placed on Calendar Senate",
    ):
        assert us.version_rank(note, None) is None, note


def test_rules_keep_the_stage_note_stage_gives():
    for note in ("Considered and Passed Senate", "Agreed to Senate"):
        assert us.version_rank(note, None)[0] == note_stage(note)[0]
    for note in ("FIRST ENGROSSMENT with House Amendments", "SECOND ENGROSSMENT with Senate Amendments"):
        assert nd.version_rank(note, None)[0] == note_stage(note)[0]


def test_fixture_has_the_measured_tied_tops_on_main():
    by_state = {"North Dakota": 0, "United States": 0}
    for bill in BILLS:
        keys = [tuple(v["old"]) for v in bill["versions"]]
        if keys.count(max(keys)) > 1:
            by_state[bill["state"]] += 1
    assert by_state == {"North Dakota": 30, "United States": 27}


def test_no_bill_has_a_tied_top_any_more():
    assert [b["bill"] for b in BILLS if _tied_top(b, _key)] == []


@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_latest_version_is_the_same_in_every_row_order(seed):
    for bill in BILLS:
        versions = list(bill["versions"])
        if seed is None:
            versions.reverse()
        else:
            random.Random(seed).shuffle(versions)
        latest = sorted(bill["versions"], key=lambda v: _key(bill, v))[-1]["note"]
        assert sorted(versions, key=lambda v: _key(bill, v))[-1]["note"] == latest, (bill["state"], bill["bill"])


def test_only_one_pair_is_left_tied_lower_down():
    # SB 2011 holds both chambers' amended papers of the first engrossment; neither is the other's successor
    left = [(b["state"], b["bill"]) for b in BILLS if len({_key(b, v) for v in b["versions"]}) < len(b["versions"])]
    assert left == [("North Dakota", "SB 2011")]


def test_every_pair_main_ordered_is_still_ordered_the_same_way():
    for bill in BILLS:
        vs = bill["versions"]
        for x in vs:
            for y in vs:
                if tuple(x["old"]) < tuple(y["old"]):
                    assert _key(bill, x) < _key(bill, y), (bill["state"], bill["bill"], x["note"], y["note"])


def test_north_dakota_sb_2239_amended_engrossment_is_the_latest():
    (bill,) = _bills("North Dakota", "SB 2239")
    assert _order(bill)[-2:] == ["FIRST ENGROSSMENT", "FIRST ENGROSSMENT with House Amendments"]


@pytest.mark.parametrize("ident,plain,amended", [
    ("HB 1510", "SECOND ENGROSSMENT", "SECOND ENGROSSMENT with Senate Amendments"),
    ("SB 2128", "SECOND ENGROSSMENT", "SECOND ENGROSSMENT with House Amendments"),
])
def test_north_dakota_second_engrossment_spot_checks(ident, plain, amended):
    (bill,) = _bills("North Dakota", ident)
    assert _order(bill)[-2:] == [plain, amended]


def test_north_dakota_conference_committee_paper_stays_last():
    bills = [b for b in BILLS if b["state"] == "North Dakota" and any("Conference" in v["note"] for v in b["versions"])
             and any("with Senate" in v["note"] or "with House" in v["note"] for v in b["versions"])]
    assert len(bills) >= 4
    for bill in bills:
        order = [n for n in _order(bill) if "Amendments" in n]
        assert "Conference Committee" in order[-1], bill["bill"]


def test_a_later_engrossment_still_follows_the_amended_one_before_it():
    first_amended = version_sort_key("FIRST ENGROSSMENT with House Amendments", "", [], None, "North Dakota")
    second = version_sort_key("SECOND ENGROSSMENT", "", [], None, "North Dakota")
    assert first_amended < second


@pytest.mark.parametrize("ident,introduced", [("S 5649", "Considered and Passed Senate"), ("SCONRES 26", "Agreed to Senate")])
def test_united_states_engrossed_in_senate_is_the_latest(ident, introduced):
    bills = [b for b in _bills("United States", ident) if any(v["note"] == "Engrossed in Senate" for v in b["versions"])]
    (bill,) = bills
    assert _order(bill) == [introduced, "Engrossed in Senate"]


def test_united_states_engrossed_in_senate_is_not_moved_past_later_papers():
    # SJRES 55, SJRES 58 and S 2226 hold "Placed on Calendar Senate" / "Printed as Passed" after "Engrossed in Senate"
    for ident, last in (("SJRES 55", "Placed on Calendar Senate"), ("S 2226", "Printed as Passed")):
        bills = [b for b in _bills("United States", ident) if any(v["note"] == "Engrossed in Senate" for v in b["versions"])]
        (bill,) = bills
        assert _order(bill)[-1] == last


def test_other_versions_keep_the_whole_key():
    assert len(OTHER) > 1000
    assert len({o["state"] for o in OTHER}) >= 30
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        if list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_rules_apply_to_their_own_state_only():
    # the same note read under another state gives note_stage's answer, not the rule's
    assert version_sort_key("FIRST ENGROSSMENT with House Amendments", "", [], None, "Oklahoma") == version_sort_key(
        "FIRST ENGROSSMENT", "", [], None, "Oklahoma"
    )
    assert version_sort_key("Agreed to Senate", "", [], None, "Michigan") == version_sort_key(
        "Engrossed in Senate", "", [], None, "Michigan"
    )
    assert version_sort_key("Considered and Passed Senate", "", [], None, "North Dakota") == version_sort_key(
        "Engrossed in Senate", "", [], None, "North Dakota"
    )
