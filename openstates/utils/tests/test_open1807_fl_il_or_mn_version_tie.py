"""
OPEN-1807: Florida, Illinois, Oregon and Minnesota versions that tied on every part of `version_sort_key` are ordered by
a rule in the state's own file (`ddp_states/<st>.py` `version_rank`), so a bill's latest version never depends on
database row order.

The fixture `fixtures/open1807_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every Florida, Illinois, Oregon and Minnesota bill that had two versions tied on the whole key on core main
    (2928012b) or holds a note one of the four rules names (376 bills; classifiable versions only, no paper the archive
    flags as not a version). `row` = the database's physical row order, `old` = the key core main gave the version.
  * `other`: up to two versions of every note shape of every jurisdiction (the four states' rule notes left out), with
    the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import fl, il, mn
from openstates.utils.version_ordering import (
    STAGE_CHAMBER_PASSAGE,
    STAGE_FINAL_PASSAGE,
    STAGE_INTRODUCED,
    origin_chamber,
    version_sort_key,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1807_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]
FOUR = ("Florida", "Illinois", "Oregon", "Minnesota")


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), bill["state"])


def _latest(bill, versions):
    keyed = [(_key(bill, v), v["note"]) for v in versions]
    return sorted(keyed, key=lambda kv: kv[0])[-1]


def _top_tied(bill, versions):
    keys = [_key(bill, v) for v in versions]
    return keys.count(max(keys)) > 1


def test_version_rank_units():
    assert fl.version_rank("S 7014 pb", "upper") == (STAGE_INTRODUCED, -1.0)
    assert fl.version_rank("S 2516E pb", None) == (STAGE_INTRODUCED, -1.0)
    for note in ("S 7014 Filed", "S 7014 c1", "S 7014 er", "H 289 Filed", "pb", "S 7014 pbx", "Committee Report pb", "S 7014 1 pb", "S7014 pb"):
        assert fl.version_rank(note, None) is None, note
    assert il.version_rank("Re-Enrolled", None) == (STAGE_FINAL_PASSAGE, 1.0)
    for note in ("Enrolled", "Engrossed", "Introduced", "Re-Enrolled Bill"):
        assert il.version_rank(note, None) is None, note
    assert _state("or").version_rank("A-Engrossed", None) == (STAGE_CHAMBER_PASSAGE, 0.0)
    assert _state("or").version_rank("B-Engrossed", None) == (STAGE_CHAMBER_PASSAGE, 1.0)
    assert _state("or").version_rank("C-Engrossed", None) == (STAGE_CHAMBER_PASSAGE, 2.0)
    for note in ("Minority Report A-Engrossed", "House Amendments to A-Engrossed", "Engrossed", "Enrolled", "a-Engrossed"):
        assert _state("or").version_rank(note, None) is None, note
    assert mn.version_rank("1st Unofficial Engrossment", None) == (STAGE_CHAMBER_PASSAGE, -1.0)
    assert mn.version_rank("12th Unofficial Engrossment", None) == (STAGE_CHAMBER_PASSAGE, -1.0)
    for note in ("1st Engrossment", "2nd Engrossment", "Introduction", "CCR-HF4188"):
        assert mn.version_rank(note, None) is None, note


def _state(code):
    import importlib

    return importlib.import_module(f"openstates.ddp_states.{code}")


def test_florida_rule_matches_every_stored_pb_note():
    notes = {v["note"] for b in BILLS if b["state"] == "Florida" for v in b["versions"] if v["note"].endswith("pb")}
    assert len(notes) > 20
    assert all(fl.version_rank(n, None) is not None for n in notes)


def test_fixture_has_the_measured_tied_tops_on_main():
    by_state = {s: 0 for s in FOUR}
    for bill in BILLS:
        keys = [tuple(v["old"]) for v in bill["versions"]]
        if keys.count(max(keys)) > 1:
            by_state[bill["state"]] += 1
    assert by_state == {"Florida": 60, "Illinois": 1, "Oregon": 1, "Minnesota": 2}


def test_no_bill_has_a_tied_top_any_more():
    assert [b["bill"] for b in BILLS if _top_tied(b, b["versions"])] == []


@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_latest_version_is_the_same_in_every_row_order(seed):
    for bill in BILLS:
        versions = list(bill["versions"])
        if seed is None:
            versions.reverse()
        else:
            random.Random(seed).shuffle(versions)
        forward = [v["note"] for v in sorted(bill["versions"], key=lambda v: _key(bill, v))]
        other = [v["note"] for v in sorted(versions, key=lambda v: _key(bill, v))]
        # the order of the versions that are still tied lower down may follow the rows; the latest never does
        assert _latest(bill, bill["versions"])[1] == _latest(bill, versions)[1], (bill["state"], bill["bill"])
        assert forward[-1] == other[-1]


def test_no_version_that_had_a_tie_lower_down_is_left_tied_except_minnesotas_two_official_engrossments():
    left = [(b["state"], b["bill"]) for b in BILLS if len({_key(b, v) for v in b["versions"]}) < len(b["versions"])]
    assert sorted(left) == [("Minnesota", "SF 2689"), ("Minnesota", "SF 3596")]


def test_every_pair_main_ordered_is_still_ordered_the_same_way():
    for bill in BILLS:
        vs = bill["versions"]
        for x in vs:
            for y in vs:
                if tuple(x["old"]) < tuple(y["old"]):
                    assert _key(bill, x) < _key(bill, y), (bill["state"], bill["bill"], x["note"], y["note"])


def _bills(state, ident):
    return [b for b in BILLS if b["state"] == state and b["bill"] == ident]


def _order(bill):
    return [v["note"] for v in sorted(bill["versions"], key=lambda v: _key(bill, v))]


def test_florida_proposed_bill_comes_before_filed():
    pairs = [b for b in _bills("Florida", "SB 7014") if any(v["note"].endswith(" pb") for v in b["versions"])]
    assert pairs
    for bill in pairs:
        order = _order(bill)
        assert order.index("S 7014 pb") < order.index("S 7014 Filed")
        assert order[-1] != "S 7014 pb"


def test_illinois_hb_2568_re_enrolled_is_the_latest():
    (bill,) = [b for b in _bills("Illinois", "HB 2568") if any(v["note"] == "Re-Enrolled" for v in b["versions"])]
    assert _order(bill)[-2:] == ["Enrolled", "Re-Enrolled"]


def test_oregon_sb_1537_b_engrossed_is_the_latest():
    (bill,) = [b for b in _bills("Oregon", "SB 1537") if any(v["note"] == "B-Engrossed" for v in b["versions"])]
    assert _order(bill)[-2:] == ["A-Engrossed", "B-Engrossed"]


@pytest.mark.parametrize("ident,official", [("SF 823", "1st Engrossment"), ("SF 3210", "2nd Engrossment")])
def test_minnesota_unofficial_engrossment_is_not_the_latest(ident, official):
    (bill,) = [
        b for b in _bills("Minnesota", ident) if any("Unofficial" in v["note"] and v["date"] for v in b["versions"])
    ]
    assert _order(bill)[-1] == official
    assert _order(bill).index("1st Unofficial Engrossment") < _order(bill).index(official)


def test_unofficial_engrossment_with_a_later_date_still_follows_its_date():
    # the date comes before the ordinal in the key, so the rule never moves an unofficial paper past a later paper
    note_a = version_sort_key("1st Unofficial Engrossment", "2025-05-02", [], None, "Minnesota")
    note_b = version_sort_key("1st Engrossment", "2025-05-01", [], None, "Minnesota")
    assert note_a > note_b


def test_other_versions_keep_the_whole_key():
    assert len(OTHER) > 2000
    assert len({o["state"] for o in OTHER}) >= 48
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        # Vermont's rule (OPEN-1808) moves its own keys on purpose; its own test, `test_open1808_vt_version_tie.py`, covers them
        if o["state"] != "Vermont"
        and list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_rules_apply_to_their_own_state_only():
    # the same note read under another state gives note_stage's answer, not the rule's
    assert version_sort_key("S 1 pb", "", [], None, "Michigan") == version_sort_key("S 1 Filed", "", [], None, "Michigan")
    assert version_sort_key("B-Engrossed", "", [], None, "Florida") == version_sort_key("A-Engrossed", "", [], None, "Florida")
    assert version_sort_key("Re-Enrolled", "", [], None, "Oregon") == version_sort_key("Enrolled", "", [], None, "Oregon")
