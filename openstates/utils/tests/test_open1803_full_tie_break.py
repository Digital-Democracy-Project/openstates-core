"""
OPEN-1803: when two versions tie on every element of the old four-element `version_sort_key`, the last two elements, the
version's first address (lower case, ascending) and then its note, settle the order, so it is the same on every read and
"latest version" never depends on the database's row order.

`fixtures/open1803_tied_bills.json.gz` is every bill of the Mac replica (2026-12-22, all states) that has two or more
classifiable versions with the same first four key elements: 3,794 bills, 26,196 versions (notes, dates and addresses
only; `row` = the database's physical row order, which the old key left standing). Ohio has none after OPEN-1802.
"""
import gzip
import itertools
import json
import os
import random

from openstates.utils.version_ordering import (
    STAGE_UNKNOWN,
    origin_chamber,
    version_sort_key,
    version_stage,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1803_tied_bills.json.gz"), "rt") as f:
    TIED = json.load(f)

BASE = "https://example.test/files"
A, B, C = f"{BASE}/a.pdf", f"{BASE}/B.pdf", f"{BASE}/c.pdf"
# two notes that tie on stage and ordinal for a state with no rule of its own
N1, N2 = "As Reported by the House Finance Committee", "As Reported by the House Rules Committee"


def key(note, urls=(), jurisdiction=None, date=""):
    return version_sort_key(note, date, urls, None, jurisdiction)


def test_the_key_ends_with_the_first_address_then_the_note():
    k = key(N1, [C, B, A])
    assert len(k) == 6
    assert k[4:] == (A, N1)  # ascending, and lower case: "B.pdf" sorts as "b.pdf", between a and c
    assert key(N1, [B, C])[4] == B.lower()
    assert key(N1)[4:] == ("", N1)
    assert key(N1, [None, ""])[4:] == ("", N1)
    assert key(N1, iter([C, A]))[4] == A  # any iterable, as before
    assert key(N1, [A, C])[:4] == key(N1, [C, A])[:4]


def test_a_full_tie_is_settled_by_address_then_note():
    assert key(N1, [A])[:4] == key(N2, [C])[:4] == key(N1, [])[:4]
    assert key(N2, [A]) < key(N1, [B])  # the address decides before the note
    assert key(N1, [A]) < key(N2, [A])  # the same address: the note decides
    assert key(N1) < key(N2)
    assert key(N2) < key(N1, [A])  # no address ("") sorts before any address


def test_the_first_four_elements_still_decide_first():
    # a later address never moves a version that stage, date, ordinal or number already placed
    assert key("As Introduced", [C]) < key(N1, [A])
    assert key(N1, [C], date="2026-01-01") < key(N1, [A], date="2026-01-02")
    assert key("Amendment 1", [C])[:4] < key("Amendment 2", [A])[:4]
    assert key("Amendment 1", [C]) < key("Amendment 2", [A])


def test_a_set_of_tied_versions_sorts_identically_in_every_input_permutation():
    versions = [(N1, [A]), (N2, [A]), (N1, [B]), (N2, [C]), (N1, []), (N2, [])]
    expected = sorted(versions, key=lambda v: key(*v))
    for perm in itertools.permutations(versions):  # 720
        assert sorted(perm, key=lambda v: key(*v)) == expected


def test_every_tied_bill_of_the_replica_sorts_identically_in_every_row_order():
    rng = random.Random(1803)
    for b in TIED:
        j = b["state"]
        origin = origin_chamber(b["bill"].split(" #")[0])
        vs = [v for v in b["versions"] if version_stage(j, v["note"], None)[0] != STAGE_UNKNOWN]

        def k(v):
            return version_sort_key(v["note"], v["date"], v["urls"], origin, j)

        expected = [v["row"] for v in sorted(vs, key=k)]
        for rows in [vs[::-1]] + [rng.sample(vs, len(vs)) for _ in range(3)]:
            assert [v["row"] for v in sorted(rows, key=k)] == expected, b["bill"]
        # versions the old four elements told apart keep their places: only tied ones are reordered among themselves
        old = sorted(vs, key=lambda v: k(v)[:4])
        assert [k(v)[:4] for v in old] == [k(v)[:4] for v in sorted(vs, key=k)], b["bill"]


def test_the_replica_counts_per_state():
    """Bills with two or more tied classifiable versions under the old key (after OPEN-1802: Ohio has none) and bills
    whose TOP is a tie (the version LegBot judges)."""
    tied, top = {}, {}
    for b in TIED:
        j = b["state"]
        origin = origin_chamber(b["bill"].split(" #")[0])
        vs = [v for v in b["versions"] if version_stage(j, v["note"], None)[0] != STAGE_UNKNOWN]
        old = [version_sort_key(v["note"], v["date"], v["urls"], origin, j)[:4] for v in vs]
        new = [version_sort_key(v["note"], v["date"], v["urls"], origin, j) for v in vs]
        tied[j] = tied.get(j, 0) + 1
        if old.count(max(old)) > 1:
            top[j] = top.get(j, 0) + 1
        assert len(set(new)) == len(new), b["bill"]  # every version of every such bill has its own key now
    assert sum(tied.values()) == 3794
    assert sum(top.values()) == 668
    assert top == TOP_TIED
    assert tied == ANY_TIED


def test_the_latest_version_changes_only_for_bills_whose_top_was_a_tie():
    """Against the replica's own row order (what api-v3 served): the latest version of 268 bills is now another one of
    the tied versions, in 14 states. Never a bill whose top the old four elements had already decided."""
    changed = {}
    for b in TIED:
        j = b["state"]
        origin = origin_chamber(b["bill"].split(" #")[0])
        vs = [v for v in b["versions"] if version_stage(j, v["note"], None)[0] != STAGE_UNKNOWN]
        vs.sort(key=lambda v: v["row"])
        old4 = [version_sort_key(v["note"], v["date"], v["urls"], origin, j)[:4] for v in vs]
        row_order_latest = sorted(vs, key=lambda v: version_sort_key(v["note"], v["date"], v["urls"], origin, j)[:4])[-1]
        latest = sorted(vs, key=lambda v: version_sort_key(v["note"], v["date"], v["urls"], origin, j))[-1]
        if latest["row"] != row_order_latest["row"]:
            changed[j] = changed.get(j, 0) + 1
            assert old4.count(max(old4)) > 1, b["bill"]
    assert changed == LATEST_CHANGED


LATEST_CHANGED = {
    "Alabama": 3, "Florida": 60, "Michigan": 20, "Mississippi": 1, "New Hampshire": 4, "New Mexico": 14,
    "North Carolina": 1, "Oklahoma": 21, "United States": 25, "Utah": 76, "Vermont": 13, "West Virginia": 1,
    "Wisconsin": 26, "Wyoming": 3,
}  # fmt: skip
ANY_TIED = {
    "Alabama": 39, "Colorado": 2, "Connecticut": 137, "Florida": 150, "Illinois": 259, "Iowa": 2, "Maine": 1,
    "Michigan": 298, "Minnesota": 4, "Mississippi": 183, "Missouri": 131, "Nebraska": 59, "New Hampshire": 198,
    "New Jersey": 33, "New Mexico": 36, "North Carolina": 32, "North Dakota": 246, "Oklahoma": 970, "Oregon": 47,
    "Tennessee": 6, "United States": 75, "Utah": 491, "Vermont": 248, "West Virginia": 13, "Wisconsin": 38,
    "Wyoming": 96,
}  # fmt: skip
TOP_TIED = {
    "Alabama": 4, "Florida": 60, "Illinois": 1, "Iowa": 2, "Michigan": 173, "Minnesota": 2, "Mississippi": 2,
    "Missouri": 10, "Nebraska": 1, "New Hampshire": 75, "New Jersey": 31, "New Mexico": 18, "North Carolina": 1,
    "North Dakota": 30, "Oklahoma": 25, "Oregon": 2, "United States": 26, "Utah": 87, "Vermont": 57,
    "West Virginia": 2, "Wisconsin": 28, "Wyoming": 31,
}  # fmt: skip
