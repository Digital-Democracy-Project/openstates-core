"""
OPEN-1813: New Mexico's "PP substitute" (nmlegis.gov's Proposed Committee Substitute, a discussion draft) ranks below the
committee's own substitute (`ddp_states/nm.py` `version_rank`), so the latest version of SB 283, SB 274 and HB 371 never
depends on database row order.

The fixture `fixtures/open1813_nm_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every New Mexico bill that holds a "PP substitute" (11 bills). `row` = the database's physical row order,
    `old` = the key core main (4f96533c) gave the version.
  * `other`: up to two versions of every note shape of every jurisdiction that is not one of the 14 states of the
    OPEN-1803 tie-rule family (and New Mexico's own other notes), with the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import nm
from openstates.utils.tests._open1803_rule_states import RULE_STATES
from openstates.utils.version_ordering import STAGE_AMENDMENT, origin_chamber, version_sort_key

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1813_nm_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]
PP = "PP substitute"


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), bill["state"])


def _order(bill, versions=None):
    return [v["note"] for v in sorted(versions or bill["versions"], key=lambda v: _key(bill, v))]


def _bill(ident):
    (bill,) = [b for b in BILLS if b["bill"] == ident]
    return bill


def test_version_rank_units():
    assert nm.version_rank(PP, "upper") == (STAGE_AMENDMENT, -0.5)
    assert nm.version_rank(" PP substitute ", None) == (STAGE_AMENDMENT, -0.5)
    for note in ("CT substitute", "JU substitute", "introduced version", "Final Version", "Amendments in Context", "PA substitute"):
        assert nm.version_rank(note, None) is None, note


def test_fixture_has_the_three_tied_tops_a_committee_substitute_decides_on_main():
    tied = []
    for bill in BILLS:
        keys = [tuple(v["old"]) for v in bill["versions"]]
        if keys.count(max(keys)) > 1:
            tied.append(bill["bill"])
    assert sorted(tied) == ["HB 371", "SB 261", "SB 274", "SB 283"]


@pytest.mark.parametrize("ident,latest", [("SB 283", "CT substitute"), ("SB 274", "FC substitute"), ("HB 371", "AF substitute")])
@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_committee_substitute_is_the_latest_in_every_row_order(ident, latest, seed):
    bill = _bill(ident)
    versions = list(bill["versions"])
    if seed is None:
        versions.reverse()
    else:
        random.Random(seed).shuffle(versions)
    assert _order(bill, versions) == ["introduced version", PP, latest]


@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_sb261_pp_is_below_both_committee_substitutes_whatever_the_row_order(seed):
    bill = _bill("SB 261")
    versions = list(bill["versions"])
    if seed is None:
        versions.reverse()
    else:
        random.Random(seed).shuffle(versions)
    assert _order(bill, versions)[:2] == ["introduced version", PP]


def test_sb261_ju_and_ru_still_tie():
    """Not decided by this rule (OPEN-1813 "Not done"): the site dates RU (2/11) before JU (2/14), but no rule reads that."""
    bill = _bill("SB 261")
    keys = {v["note"]: _key(bill, v) for v in bill["versions"]}
    assert keys["JU substitute"] == keys["RU substitute"] > keys[PP]


def test_only_sb261_has_a_tied_top_any_more():
    tied = [b["bill"] for b in BILLS if [_key(b, v) for v in b["versions"]].count(max(_key(b, v) for v in b["versions"])) > 1]
    assert tied == ["SB 261"]


def test_pp_keeps_its_stage_and_sits_above_the_introduced_text():
    for bill in BILLS:
        by_note = {v["note"]: _key(bill, v) for v in bill["versions"]}
        assert by_note[PP][0] == STAGE_AMENDMENT
        assert by_note["introduced version"] < by_note[PP]


def test_every_other_new_mexico_pair_main_ordered_is_still_ordered_the_same_way():
    for bill in BILLS:
        vs = bill["versions"]
        for x in vs:
            for y in vs:
                if tuple(x["old"]) < tuple(y["old"]) and PP not in (x["note"], y["note"]):
                    assert _key(bill, x) < _key(bill, y), (bill["bill"], x["note"], y["note"])


def test_other_versions_keep_the_whole_key():
    assert len(OTHER) > 1500
    assert len({o["state"] for o in OTHER}) >= 30
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        if o["state"] not in RULE_STATES or o["state"] == "New Mexico"
        if list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_rule_applies_to_new_mexico_only():
    assert version_sort_key(PP, "", [], None, "Michigan") == version_sort_key("CT substitute", "", [], None, "Michigan")
    assert version_sort_key(PP, "", [], None, "New Mexico") < version_sort_key("CT substitute", "", [], None, "New Mexico")
