"""
OPEN-1808: Vermont versions that tied on every part of `version_sort_key` are ordered by a rule in
`ddp_states/vt.py` (`version_rank`), so a bill's latest version never depends on database row order.

The fixture `fixtures/open1808_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every Vermont bill (248) that had two versions tied on the whole key on core main (0925dc79) or holds an
    "(Unofficial)" or "As Passed by Both House and Senate" paper (classifiable versions only, no paper the archive flags as
    not a version). `row` = the database's physical row order, `old` = the key core main gave the version.
  * `other`: up to two versions of every note shape of every jurisdiction that has no per-state tie rule in the OPEN-1803
    family (the 14 states of that family are left out), with the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import vt
from openstates.utils.version_ordering import (
    STAGE_CHAMBER_PASSAGE,
    STAGE_ENACTED,
    STAGE_FINAL_PASSAGE,
    origin_chamber,
    version_sort_key,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1808_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), bill["state"])


def _order(bill):
    return [v["note"] for v in sorted(bill["versions"], key=lambda v: _key(bill, v))]


def _bill(ident):
    (bill,) = [b for b in BILLS if b["bill"] == ident]
    return bill


def test_version_rank_units():
    assert vt.version_rank("As Passed By the House (Official)", "lower") is None
    assert vt.version_rank("As Passed By the House (Unofficial)", None) == (STAGE_CHAMBER_PASSAGE, 0.26)
    assert vt.version_rank("As Passed by Both House and Senate (Official)", None) == (STAGE_CHAMBER_PASSAGE, 0.3)
    assert vt.version_rank("As Passed by Both House and Senate (Unofficial)", None) == (STAGE_CHAMBER_PASSAGE, 0.31)
    # the scraper's link text on the end of the parenthesis changes nothing
    assert vt.version_rank("As Passed by Both House and Senate (OfficialOpens in a new window)", None) == (
        STAGE_CHAMBER_PASSAGE,
        0.3,
    )
    assert vt.version_rank("As Passed By the Senate (UnofficialOpens in a new window)", None) == (
        STAGE_CHAMBER_PASSAGE,
        0.26,
    )
    for note in ("As Introduced", "As Adopted", "As Enacted", "Act Summary", "As Adopted By the House (Official)"):
        assert vt.version_rank(note, None) is None, note


def test_fixture_has_the_measured_tied_tops_on_main():
    tied = [b for b in BILLS if [tuple(v["old"]) for v in b["versions"]].count(max(tuple(v["old"]) for v in b["versions"])) > 1]
    assert len(tied) == 57
    assert len(BILLS) == 248


def test_no_bill_has_a_tied_top_any_more():
    for bill in BILLS:
        keys = [_key(bill, v) for v in bill["versions"]]
        assert keys.count(max(keys)) == 1, bill["bill"]


@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_latest_version_is_the_same_in_every_row_order(seed):
    for bill in BILLS:
        versions = list(bill["versions"])
        if seed is None:
            versions.reverse()
        else:
            random.Random(seed).shuffle(versions)
        assert sorted(bill["versions"], key=lambda v: _key(bill, v))[-1]["note"] == sorted(
            versions, key=lambda v: _key(bill, v)
        )[-1]["note"], bill["bill"]


def test_every_pair_main_ordered_is_still_ordered_the_same_way():
    for bill in BILLS:
        for x in bill["versions"]:
            for y in bill["versions"]:
                if tuple(x["old"]) < tuple(y["old"]):
                    assert _key(bill, x) < _key(bill, y), (bill["bill"], x["note"], y["note"])


def test_the_latest_of_a_bill_with_the_both_chambers_paper_is_its_unofficial_print():
    four = [b for b in BILLS if any(v["note"].startswith("As Passed by Both") for v in b["versions"])]
    assert len(four) >= 13
    for bill in four:
        assert _order(bill)[-1] in (
            "As Passed by Both House and Senate (Unofficial)",
            "As Enacted",
            "Act Summary",
        ), bill["bill"]
        order = _order(bill)
        both = [n for n in order if n.startswith("As Passed by Both")]
        one = [n for n in order if n.startswith("As Passed By the")]
        assert all(order.index(o) < order.index(b) for o in one for b in both), bill["bill"]


def test_h_244_unofficial_print_is_the_latest_house_paper():
    assert _order(_bill("H 244"))[-2:] == ["As Passed By the House (Official)", "As Passed By the House (Unofficial)"]


def test_s_230_both_chambers_unofficial_is_the_latest_of_four():
    order = _order(_bill("S 230"))
    assert order[-4:] == [
        "As Passed By the Senate (Official)",
        "As Passed By the Senate (Unofficial)",
        "As Passed by Both House and Senate (Official)",
        "As Passed by Both House and Senate (Unofficial)",
    ]


def test_unofficial_print_of_every_pair_ranks_after_the_official_one():
    pairs = 0
    for bill in BILLS:
        order = _order(bill)
        for note in order:
            if note.endswith("(Unofficial)"):
                official = note[: -len("(Unofficial)")] + "(Official)"
                if official in order:
                    pairs += 1
                    assert order.index(note) > order.index(official), (bill["bill"], note)
    assert pairs > 200


def test_other_versions_keep_the_whole_key():
    assert len(OTHER) > 1500
    assert len({o["state"] for o in OTHER}) >= 36
    assert "Vermont" not in {o["state"] for o in OTHER}
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        if list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_rules_apply_to_vermont_only():
    # the same notes read under another state give note_stage's answer, not the rule's
    for state in ("Michigan", "Ohio", "Texas"):
        assert version_sort_key("As Passed by Both House and Senate (Official)", "", [], None, state) == version_sort_key(
            "As Passed By the House (Official)", "", [], None, state
        )
        assert version_sort_key("As Passed By the House (Unofficial)", "", [], None, state) == version_sort_key(
            "As Passed By the House (Official)", "", [], None, state
        )


def test_stage_is_untouched():
    assert version_sort_key("As Adopted", "", [], None, "Vermont")[0] == STAGE_FINAL_PASSAGE
    assert version_sort_key("As Enacted", "", [], None, "Vermont")[0] == STAGE_ENACTED


def test_every_vermont_version_the_rule_does_not_name_keeps_its_exact_key():
    kept = 0
    for bill in BILLS:
        for v in bill["versions"]:
            if "(Unofficial" in v["note"] or "Both House and Senate" in v["note"]:
                continue
            assert list(_key(bill, v)) == v["old"], (bill["bill"], v["note"])
            kept += 1
    assert kept > 800


def test_steps_stay_inside_the_gap_to_the_neighbouring_stage_ordinals():
    # Vermont's stage-2 ordinals are 0.0 (adopted) and 0.25 (passed); the rule's results are 0.26, 0.30 and 0.31:
    # above 0.0, never reaching a next whole step, and the unofficial print stays above its own official print
    unofficial = vt.version_rank("As Passed By the House (Unofficial)", None)[1]
    both_unofficial = vt.version_rank("As Passed by Both House and Senate (Unofficial)", None)[1]
    both_official = vt.version_rank("As Passed by Both House and Senate (Official)", None)[1]
    assert 0.0 < 0.25 < unofficial < both_official < both_unofficial < 1.0
