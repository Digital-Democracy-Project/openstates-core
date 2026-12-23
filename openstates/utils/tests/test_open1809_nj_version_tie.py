"""
OPEN-1809: New Jersey's committee substitutes and their reprints that tied on every part of `version_sort_key` are ordered
by the date in the note, then the reprint number (`ddp_states/nj.py` `version_rank`), so a bill's latest version never
depends on database row order.

The fixture `fixtures/open1809_nj_versions.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every New Jersey bill with two versions tied on the whole key on core main (0925dc79) or holding a committee
    substitute or a reprint of a substitute (94 bills; classifiable versions only). `row` = the database's physical row
    order, `old` = the key core main gave the version.
  * `other`: one version of every note shape (digits as N, dated or not) of the 38 jurisdictions that have no rule in
    the OPEN-1803 family, with the key core main gave.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import nj
from openstates.utils.version_ordering import STAGE_AMENDMENT, origin_chamber, version_sort_key

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1809_nj_versions.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]
# the bills the rule is about: a substitute or a reprint of one. Four bills tie on "Introduced Version" vs
# "Introduced Version <committee> <date> TR" (only one note carries a date): reported on the ticket, not ruled.
INTRODUCED_PAIRS = {"A 2078", "A 2236", "SJR 57", "A 2519"}


def _key(bill, v):
    return version_sort_key(v["note"], v["date"], v["urls"], origin_chamber(bill["bill"]), "New Jersey")


def _top_tied(bill, versions=None):
    keys = [_key(bill, v) for v in (versions or bill["versions"])]
    return keys.count(max(keys)) > 1


def _order(bill, versions=None):
    return [v["note"] for v in sorted(versions or bill["versions"], key=lambda v: _key(bill, v))]


def _bill(ident):
    (bill,) = [b for b in BILLS if b["bill"] == ident]
    return bill


def test_version_rank_units():
    rank = nj.version_rank
    sub = rank("Assembly Committee Substitute ATU 6/4/26 ACS", None)
    assert sub[0] == STAGE_AMENDMENT and 0 < sub[1] < 1
    assert rank("Senate Committee Substitute 5/11/26 SCS", None)[0] == STAGE_AMENDMENT  # no committee code
    # later date later; same date: the substitute, then its reprints by number
    a = rank("Assembly Committee Substitute AHE 5/14/26 ACS", None)
    b = rank("Reprint of Substitute AAP 6/8/26 1R ACS", None)
    c = rank("Reprint of Substitute Assembly 6/11/26 2R ACS", None)
    assert a < b < c
    same_day = [
        rank("Assembly Committee Substitute AHE 6/8/26 ACS", None),
        rank("Reprint of Substitute AAP 6/8/26 ACS", None),
        rank("Reprint of Substitute AAP 6/8/26 1R ACS", None),
        rank("Reprint of Substitute AAP 6/8/26 2R ACS", None),
    ]
    assert same_day == sorted(same_day) and len(set(same_day)) == 4
    # the date decides across years and months, and stays below 1 (below a plain "Reprint <N>R", ordinal N)
    assert rank("Senate Committee Substitute SCM 12/31/26 SCS", None) < rank("Senate Committee Substitute SCM 1/2/27 SCS", None)
    assert rank("Reprint of Substitute SBA 6/28/26 3R SCS", None)[1] < 1
    # no reprint number, however large, reaches the next day's substitute; the numbers keep rising
    for n in (1, 99, 100, 101, 10**6):
        assert rank(f"Reprint of Substitute SBA 6/28/26 {n}R SCS", None) < rank("Senate Committee Substitute SBA 6/29/26 SCS", None)
    ns = [rank(f"Reprint of Substitute SBA 6/28/26 {n}R SCS", None) for n in (1, 2, 99, 100, 101, 1000)]
    assert ns == sorted(ns) and len(set(ns)) == len(ns)
    for note in (
        "Introduced Version",
        "Introduced Version ACE 2/12/26 TR",
        "Reprint ABU 6/28/26 2R",
        "Reprint Senate 5/28/26 2R",
        "Assembly Committee Substitute ATU ACS",  # no date
        "Assembly Committee Substitute ATU 13/45/26 ACS",  # not a date
        "Reprint of Substitute",
        "Conditional Veto",
    ):
        assert rank(note, None) is None, note


def test_fixture_has_the_measured_tied_tops_on_main():
    tied = [b["bill"] for b in BILLS if [tuple(v["old"]) for v in b["versions"]].count(max(tuple(v["old"]) for v in b["versions"])) > 1]
    assert len(tied) == 31
    assert INTRODUCED_PAIRS <= set(tied)


def test_every_substitute_family_bill_that_tied_is_untied_now():
    assert sorted(b["bill"] for b in BILLS if _top_tied(b)) == sorted(INTRODUCED_PAIRS)


@pytest.mark.parametrize("seed", [None, 1, 2, 3, 4])
def test_latest_version_is_the_same_in_every_row_order(seed):
    for bill in BILLS:
        if bill["bill"] in INTRODUCED_PAIRS:
            continue
        versions = list(bill["versions"])
        if seed is None:
            versions.reverse()
        else:
            random.Random(seed).shuffle(versions)
        assert _order(bill)[-1] == _order(bill, versions)[-1], bill["bill"]


def test_every_pair_main_ordered_is_still_ordered_the_same_way():
    # the rule moves no version past another that main already placed: only ties are broken
    # (A 4085 is the one bill whose substitutes carried the original bill's number as ordinal; see the next test)
    flipped = []
    for bill in BILLS:
        for x in bill["versions"]:
            for y in bill["versions"]:
                if tuple(x["old"]) < tuple(y["old"]) and not _key(bill, x) < _key(bill, y):
                    flipped.append((bill["bill"], x["note"], y["note"]))
    assert sorted({f[0] for f in flipped}) == ["A 4085"]


def test_a_4085_three_reprints_follow_their_dates():
    # main read the "A4523" in the notes of three papers as their ordinal (4523) and put the newest reprint first
    assert _order(_bill("A 4085")) == [
        "Introduced Version",
        "Assembly Committee Substitute ACO 3/19/26 ACS A4523",
        "Reprint of Substitute ACE 5/14/26 1R ACS A4523",
        "Reprint of Substitute AAP 6/23/26 2R ACS A4523",
        "Reprint of Substitute ABU 6/28/26 3R ACS",
    ]


def test_a_3980_the_reprint_is_the_latest():
    assert _order(_bill("A 3980"))[-2:] == [
        "Assembly Committee Substitute ATU 6/4/26 ACS",
        "Reprint of Substitute AST 12/10/26 1R ACS",
    ]


def test_a_2218_substitute_then_reprints_in_order():
    assert _order(_bill("A 2218"))[-3:] == [
        "Assembly Committee Substitute AHE 5/14/26 ACS",
        "Reprint of Substitute AAP 6/8/26 1R ACS",
        "Reprint of Substitute Assembly 6/11/26 2R ACS",
    ]


def test_s_1270_reprints_follow_the_substitute():
    assert _order(_bill("S 1270"))[-3:] == [
        "Senate Committee Substitute SJU 6/11/26 SCS S2566",
        "Reprint of Substitute SBA 6/24/26 1R SCS S2566",
        "Reprint of Substitute SBA 6/28/26 2R SCS S2566",
    ]


def test_the_date_order_is_the_file_family_order():
    # the address (`3980_U1.HTM` < `3980_R1.HTM`, U before R, a higher number later) gives the same order as the note,
    # for every bill of the fixture that holds a substitute and its reprints
    import re

    checked = 0
    for bill in BILLS:
        if bill["bill"] in INTRODUCED_PAIRS:
            continue
        fam = [v for v in bill["versions"] if "Substitute" in v["note"]]
        if len(fam) < 2:
            continue

        def addr(v):
            m = re.search(r"_([UR])([0-9]+)[a-z]?\.HTM", v["urls"][0])
            return (m.group(1) == "R", int(m.group(2)))

        by_note = [v["note"] for v in sorted(fam, key=lambda v: _key(bill, v))]
        by_file = [v["note"] for v in sorted(fam, key=addr)]
        assert by_note == by_file, bill["bill"]
        checked += 1
    assert checked >= 27


def test_other_states_keep_the_whole_key():
    assert len(OTHER) > 2000
    assert len({o["state"] for o in OTHER}) >= 36
    changed = [
        (o["state"], o["bill"], o["note"])
        for o in OTHER
        if list(version_sort_key(o["note"], o["date"], o["urls"], origin_chamber(o["bill"]), o["state"])) != o["key"]
    ]
    assert changed == []


def test_the_rule_applies_to_new_jersey_only():
    note = "Reprint of Substitute AST 12/10/26 1R ACS"
    other = "Assembly Committee Substitute ATU 6/4/26 ACS"
    assert version_sort_key(note, "", [], None, "Florida") == version_sort_key(other, "", [], None, "Florida")
    assert version_sort_key(note, "", [], None, "New Jersey") > version_sort_key(other, "", [], None, "New Jersey")
