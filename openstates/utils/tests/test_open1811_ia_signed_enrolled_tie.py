"""
OPEN-1811: Iowa's "Signed Enrolled Bill (PDF)" ranks below "Enrolled" (`ddp_states/ia.py` `version_rank`), so the latest
version of SJR 9 and SJR 11 never depends on database row order.

The fixture `fixtures/open1811_ia_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every Iowa bill that holds a "Signed Enrolled Bill (PDF)" version the archive does not flag as not a version
    (28 bills; SJR 9 and SJR 11 are the two that tied). `row` = the database's physical row order, `old` = the key core
    main (0925dc79) gave the version.
  * `other`: up to two versions of every note shape of every jurisdiction that is not one of the 14 states of the
    OPEN-1803 tie-rule family (and Iowa's own other notes), with the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import ia
from openstates.utils.version_ordering import STAGE_FINAL_PASSAGE, origin_chamber, version_sort_key

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1811_ia_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]
SIGNED = "Signed Enrolled Bill (PDF)"


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), bill["state"])


def _order(bill, versions=None):
    return [v["note"] for v in sorted(versions or bill["versions"], key=lambda v: _key(bill, v))]


def _bill(ident):
    (bill,) = [b for b in BILLS if b["bill"] == ident and any(v["note"] == "Enrolled" for v in b["versions"])]
    return bill


def test_version_rank_units():
    assert ia.version_rank(SIGNED, "upper") == (STAGE_FINAL_PASSAGE, -1.0)
    assert ia.version_rank(" " + SIGNED, None) == (STAGE_FINAL_PASSAGE, -1.0)
    for note in ("Enrolled", "Enrolled with Governor's Action", "Signed Enrolled Bill", "Introduced", "Reprinted (Marked Up)"):
        assert ia.version_rank(note, None) is None, note


def test_fixture_has_the_two_tied_tops_on_main():
    tied = []
    for bill in BILLS:
        keys = [tuple(v["old"]) for v in bill["versions"]]
        if keys.count(max(keys)) > 1:
            tied.append(bill["bill"])
    assert sorted(tied) == ["SJR 11", "SJR 9"]


@pytest.mark.parametrize("ident", ["SJR 9", "SJR 11"])
@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_enrolled_is_the_latest_in_every_row_order(ident, seed):
    bill = _bill(ident)
    versions = list(bill["versions"])
    if seed is None:
        versions.reverse()
    else:
        random.Random(seed).shuffle(versions)
    assert _order(bill, versions)[-2:] == [SIGNED, "Enrolled"]


def test_no_iowa_bill_has_a_tied_top_any_more():
    for bill in BILLS:
        keys = [_key(bill, v) for v in bill["versions"]]
        assert keys.count(max(keys)) == 1, bill["bill"]


def test_every_other_iowa_pair_main_ordered_is_still_ordered_the_same_way():
    for bill in BILLS:
        vs = bill["versions"]
        for x in vs:
            for y in vs:
                if tuple(x["old"]) < tuple(y["old"]) and SIGNED not in (x["note"], y["note"]):
                    assert _key(bill, x) < _key(bill, y), (bill["bill"], x["note"], y["note"])


def test_other_versions_keep_the_whole_key():
    assert len(OTHER) > 1500
    assert len({o["state"] for o in OTHER}) >= 30
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        if list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_rule_applies_to_iowa_only():
    assert version_sort_key(SIGNED, "", [], None, "Michigan") == version_sort_key("Enrolled", "", [], None, "Michigan")
    assert version_sort_key(SIGNED, "", [], None, "Iowa") < version_sort_key("Enrolled", "", [], None, "Iowa")
