"""
OPEN-1806: New Hampshire's "As Amended by the House/Senate" (and "(2nd)") papers and Wisconsin's "Senate/Assembly
Substitute Amendment N" papers are ordered by the bill's origin chamber, so a bill's latest version no longer depends on
database row order.

`fixtures/open1806_nh_wi_versions.json.gz` is every New Hampshire and Wisconsin version on the Mac replica (2026-12-23:
4,325 bills, 6,533 versions; notes only, `row` = the database's physical row order, `not_a_version` = api-v3 leaves it out). `fixtures/open1806_other_state_keys.json.gz`
is every distinct (jurisdiction, note, origin chamber) of the other 48 jurisdictions with the whole `version_sort_key`
on main before this change.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import nh, wi
from openstates.utils import version_ordering
from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_UNKNOWN, origin_chamber, version_sort_key, version_stage
from openstates.utils.tests._open1803_rule_states import RULE_STATES

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")


def _load(name):
    with gzip.open(os.path.join(_HERE, name), "rt") as f:
        return json.load(f)


BILLS = _load("open1806_nh_wi_versions.json.gz")
OTHER = _load("open1806_other_state_keys.json.gz")
H, H2, S, S2 = (
    "As Amended by the House",
    "As Amended by the House (2nd)",
    "As Amended by the Senate",
    "As Amended by the Senate (2nd)",
)


def _key(b, v):
    return version_sort_key(v["note"], "", [], origin_chamber(b["bill"].split(" #")[0]), b["state"])


def _old_key(b, v, monkeypatch):
    monkeypatch.setattr(version_ordering, "_VERSION_RANKS", {})
    try:
        return _key(b, v)
    finally:
        monkeypatch.undo()


def _real(b):
    # api-v3 leaves out a version whose stage is unknown and one whose archived document is flagged "not a bill version"
    return [
        v
        for v in b["versions"]
        if version_stage(b["state"], v["note"])[0] != STAGE_UNKNOWN and not v.get("not_a_version")
    ]


def _bills(ident):
    return [b for b in BILLS if b["bill"].split(" #")[0] == ident]


def _top_tied(b, key):
    keys = [key(b, v) for v in _real(b)]
    return bool(keys) and keys.count(max(keys)) > 1


def test_new_hampshire_names_rank_the_origin_chamber_first_and_a_2nd_paper_after_its_first():
    assert nh.version_rank(H, "house") == (STAGE_AMENDMENT, 0.0)
    assert nh.version_rank(H2, "house") == (STAGE_AMENDMENT, 0.1)
    assert nh.version_rank(S, "house") == (STAGE_AMENDMENT, 0.1)
    assert nh.version_rank(S2, "house") == (STAGE_AMENDMENT, 0.2)
    assert nh.version_rank(S, "senate") == (STAGE_AMENDMENT, 0.0)
    assert nh.version_rank(S2, "senate") == (STAGE_AMENDMENT, 0.1)
    assert nh.version_rank(H, "senate") == (STAGE_AMENDMENT, 0.1)
    assert nh.version_rank(H2, "senate") == (STAGE_AMENDMENT, 0.2)


@pytest.mark.parametrize(
    "note",
    [
        "Introduced",
        "Version adopted by both bodies",
        "CHAPTERED FINAL VERSION",
        "Amendment: # 2025-0366s",
        "As Amended by the House (3rd)",
        "As Amended by the Governor",
        "as amended by the house",
        "As Amended by the House ",
        "Ought to Pass with Amendment",
    ],
)
def test_new_hampshire_rank_names_only_the_four_exact_notes(note):
    assert nh.version_rank(note, "house") is None


def test_no_origin_chamber_keeps_note_stage():
    for origin in (None, ""):
        assert nh.version_rank(H, origin) is None
        assert wi.version_rank("Senate Substitute Amendment 1", origin) is None
    assert version_sort_key(S, "", [], None, "New Hampshire")[:3] == (STAGE_AMENDMENT, "", 0.0)


def test_wisconsin_substitute_amendments_rank_the_senate_bills_own_chamber_first():
    assert wi.version_rank("Senate Substitute Amendment 1", "senate") == (STAGE_AMENDMENT, 1.0)
    assert wi.version_rank("Assembly Substitute Amendment 1", "senate") == (STAGE_AMENDMENT, 1.5)
    assert wi.version_rank("Senate Substitute Amendment 2", "senate") == (STAGE_AMENDMENT, 2.0)
    assert wi.version_rank("Assembly Substitute Amendment 12", "senate") == (STAGE_AMENDMENT, 12.5)
    # the plain amendments and the other notes are not named
    for note in ("Senate Amendment 1", "Assembly Amendment 1", "Bill Text", "Text as Enrolled", "Senate Substitute Amendment"):
        assert wi.version_rank(note, "senate") is None
    # Wisconsin's Assembly bills (AB, AJR, AR) have no origin chamber in core: unchanged
    assert wi.version_rank("Assembly Substitute Amendment 1", origin_chamber("AB 123")) is None


def test_the_other_chambers_paper_is_never_before_the_origin_chambers_of_the_same_number():
    for n in (1, 2, 5):
        a = version_sort_key(f"Senate Substitute Amendment {n}", "", [], "senate", "Wisconsin")
        b = version_sort_key(f"Assembly Substitute Amendment {n}", "", [], "senate", "Wisconsin")
        assert a < b < version_sort_key(f"Senate Substitute Amendment {n + 1}", "", [], "senate", "Wisconsin")


def test_every_nh_and_wi_bill_sorts_the_same_in_every_row_order():
    """Versions that do not tie are in the same order whatever the rows' order; the rest is the 45 bills of the next test."""
    rng = random.Random(1806)
    for b in BILLS:
        versions = _real(b)
        orders = [versions, versions[::-1]] + [rng.sample(versions, len(versions)) for _ in range(4)]
        keys = [[_key(b, v) for v in sorted(rows, key=lambda v: _key(b, v))] for rows in orders]
        assert all(k == keys[0] for k in keys), b["bill"]


def test_the_top_of_76_bills_was_tied_and_now_only_45_are(monkeypatch):
    before = {b["bill"] for b in BILLS if _top_tied(b, lambda b, v: _old_key(b, v, monkeypatch))}
    after = {b["bill"] for b in BILLS if _top_tied(b, _key)}
    assert len(before) == 76
    assert sum(b["state"] == "Wisconsin" for b in BILLS if b["bill"] in before) == 1
    assert after <= before and len(after) == 45
    # 42 hold only "Amendment: <year>-<nnnn><letter>" papers (a stored text that is a 149-character stub: not an ordering
    # question), 3 are the shape the names cannot decide: the origin chamber's first and "(2nd)" paper and the other
    # chamber's first paper

    def tied_notes(b):
        keys = {id(v): _key(b, v) for v in _real(b)}
        return [v["note"] for v in _real(b) if keys[id(v)] == max(keys.values())]

    stubs = {b["bill"] for b in BILLS if b["bill"] in after and all(n.startswith("Amendment:") for n in tied_notes(b))}
    assert len(stubs) == 42
    assert sorted(x.split(" #")[0] for x in after - stubs) == ["HB 1130", "HB 1542", "HB 1571"]


def _one(ident, notes):
    (b,) = [
        x
        for x in _bills(ident)
        if x["state"] == "New Hampshire" and sorted(v["note"] for v in x["versions"]) == sorted(notes)
    ]
    return b


@pytest.mark.parametrize(
    "ident, expected",
    [
        ("HB 1419", ["Introduced", H, S]),
        ("HB 1458", ["Introduced", H, H2]),
        ("HB 1499", ["Introduced", H, S, S2]),
    ],
)
def test_named_new_hampshire_bills_come_out_in_the_origin_chambers_order_in_every_read_order(ident, expected):
    b = _one(ident, expected)
    for rows in (b["versions"], b["versions"][::-1]):
        assert [v["note"] for v in sorted(rows, key=lambda v: _key(b, v))] == expected


def test_a_bill_holding_both_chambers_two_papers_ends_with_the_other_chambers_2nd_paper():
    """SB 557 (a Senate bill): the Senate's papers first; the Senate's "(2nd)" and the House's first paper are level (the
    names do not say), the House's "(2nd)" last, which is the one convention the key cannot avoid."""
    b = _one("SB 557", [S, S2, H, H2, "Introduced"])
    for rows in (b["versions"], b["versions"][::-1]):
        notes = [v["note"] for v in sorted(rows, key=lambda v: _key(b, v))]
        assert notes[0] == "Introduced" and notes[1] == S and notes[-1] == H2 and set(notes[2:4]) == {S2, H}


def test_wisconsin_sb_248_is_senate_substitute_then_assembly_substitute_in_every_read_order():
    (b,) = [b for b in _bills("SB 248") if b["state"] == "Wisconsin" and any("Substitute" in v["note"] for v in b["versions"])]
    for rows in (b["versions"], b["versions"][::-1]):
        assert [v["note"] for v in sorted(rows, key=lambda v: _key(b, v))][-2:] == [
            "Senate Substitute Amendment 1",
            "Assembly Substitute Amendment 1",
        ]


def test_the_undecided_papers_are_level_not_guessed():
    for ident in ("HB 1130", "HB 1542", "HB 1571"):
        b = _one(ident, [H, H2, S, "Introduced"])
        keys = {v["note"]: _key(b, v) for v in b["versions"]}
        assert keys[H2] == keys[S] > keys[H]


def test_no_other_state_changes():
    assert len(OTHER) == 88255
    assert len({row[0] for row in OTHER}) >= 48
    for jurisdiction, note, origin, before in OTHER:
        if jurisdiction in RULE_STATES:  # each rule state's own tests cover its own keys
            continue
        assert list(version_sort_key(note, "", [], origin, jurisdiction)) == before, (jurisdiction, note, origin)


def test_the_new_hampshire_and_wisconsin_names_under_another_state_are_unchanged():
    for note in (H, H2, S, S2, "Senate Substitute Amendment 1", "Assembly Substitute Amendment 1"):
        for origin in ("house", "senate"):
            for state in ("Ohio", "Michigan", None):
                assert version_sort_key(note, "", [], origin, state)[:3] == (
                    version_stage(state, note)[0],
                    "",
                    version_stage(state, note)[1],
                )
