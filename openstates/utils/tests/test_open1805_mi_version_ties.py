"""
OPEN-1805 (under OPEN-1803): Michigan's versions that tie on every element of `version_sort_key` are ordered by
`ddp_states/mi.py` `version_rank` (a "Public Act" after the concurred bill; the other chamber's "As Passed by ..." /
"As Adopted by ..." after the bill's origin chamber's), so a bill's latest version never depends on database row order.

`fixtures/open1805_mi_versions.json.gz` is every Michigan version on the Mac replica (2026-12-23: 4,525 bills, 9,061
versions; notes and addresses only, `row` = the database's physical row order, which the old key left standing).
`fixtures/open1805_other_state_keys.json.gz` is every distinct (state, note, origin chamber) of the other 51 jurisdictions
(88,436 of them) with `version_sort_key`'s answer on main before this change.
"""
import gzip
import json
import os
import random

import pytest

from openstates.ddp_states import mi
from openstates.utils.tests._open1803_rule_states import RULE_STATES
from openstates.utils.version_ordering import STAGE_ENACTED, STAGE_CHAMBER_PASSAGE, note_stage, origin_chamber, version_sort_key

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")


def _load(name):
    with gzip.open(os.path.join(_HERE, name), "rt") as f:
        return json.load(f)


MICHIGAN = _load("open1805_mi_versions.json.gz")
OTHER = _load("open1805_other_state_keys.json.gz")


def _key(bill, v, state="Michigan"):
    return version_sort_key(v["note"], "", v["urls"], origin_chamber(bill), state)


def _old_key(bill, v):
    # no jurisdiction name = no state rule: Michigan's key before this change (its notes use only the shared rules)
    return _key(bill, v, None)


def _tied_top(bill, versions, key):
    keys = [key(bill, v) for v in versions]
    return keys.count(max(keys)) > 1


def test_a_public_act_is_a_step_after_the_concurred_bill_whatever_the_origin():
    for origin in ("house", "senate", None):
        assert mi.version_rank("Public Act", origin) == (STAGE_ENACTED, 0.01)
    assert mi.version_rank("House Concurred Bill", "house") is None
    assert mi.version_rank("Senate Concurred Bill", "house") is None
    for note in ("House Concurred Bill", "Senate Concurred Bill"):
        for origin in ("house", "senate"):
            assert version_sort_key(note, "", [], origin, "Michigan") < version_sort_key("Public Act", "", [], origin, "Michigan")


@pytest.mark.parametrize("note", ["As Passed by the House", "As Passed by the Senate", "As Adopted by the House", "As Adopted by the Senate"])
def test_the_other_chambers_paper_is_a_step_after_the_origin_chambers(note):
    chamber = "house" if note.endswith("House") else "senate"
    other = "senate" if chamber == "house" else "house"
    stage, ordinal = note_stage(note)
    assert mi.version_rank(note, chamber) is None  # the origin chamber's paper keeps note_stage's rank
    assert mi.version_rank(note, other) == (stage, ordinal + 0.01)
    assert stage == STAGE_CHAMBER_PASSAGE
    assert mi.version_rank(note, None) is None  # origin unknown: nothing to say


def test_the_stage_never_changes_and_the_step_stays_below_the_neighbouring_ordinals():
    for b in MICHIGAN:
        for v in b["versions"]:
            assert _key(b["bill"], v)[0] == _old_key(b["bill"], v)[0], (b["bill"], v["note"])
            assert 0 <= _key(b["bill"], v)[2] - _old_key(b["bill"], v)[2] <= 0.01 + 1e-9


def test_other_notes_keep_their_rank():
    for note in ("House Introduced Bill", "Substitute (H-1) - 2", "Senate Enrolled Bill", "Conference Report", "Local Act", "House Adopted Resolution"):
        assert mi.version_rank(note, "house") is None and mi.version_rank(note, "senate") is None


def test_every_michigan_bill_sorts_the_same_in_every_row_order():
    rng = random.Random(1805)
    for b in MICHIGAN:
        versions = b["versions"]
        orders = [versions, versions[::-1]] + [rng.sample(versions, len(versions)) for _ in range(3)]
        tops = set()
        for rows in orders:
            ordered = sorted(rows, key=lambda v: _key(b["bill"], v))
            tops.add(ordered[-1]["row"])
        assert len(tops) == 1, b["bill"]
        assert not _tied_top(b["bill"], versions, _key), b["bill"]


def test_169_tied_tops_become_0_and_the_latest_no_longer_depends_on_row_order():
    tied_before = [b for b in MICHIGAN if _tied_top(b["bill"], b["versions"], _old_key)]
    assert len(tied_before) == 169
    assert sum(_tied_top(b["bill"], b["versions"], _key) for b in MICHIGAN) == 0
    changed_in_row_order = changed_with_reversed_rows = 0
    for b in MICHIGAN:
        fwd = sorted(b["versions"], key=lambda v: _old_key(b["bill"], v))[-1]
        rev = sorted(b["versions"][::-1], key=lambda v: _old_key(b["bill"], v))[-1]
        new = sorted(b["versions"], key=lambda v: _key(b["bill"], v))[-1]
        changed_in_row_order += fwd["row"] != new["row"]
        changed_with_reversed_rows += rev["row"] != new["row"]
    # the replica's own row order happened to put the Public Act and the later chamber's paper last; read backwards,
    # all 169 would have had the earlier paper as latest
    assert changed_in_row_order == 0
    assert changed_with_reversed_rows == 169


def test_no_other_michigan_bill_changes_its_order():
    """The 4,356 bills whose top was not a tie keep exactly the order they had; their keys may move by the step (129 hold
    a Public Act or the other chamber's paper below the top) but never past a neighbour."""
    untied = [b for b in MICHIGAN if not _tied_top(b["bill"], b["versions"], _old_key)]
    assert len(untied) == 4525 - 169
    moved_key = 0
    for b in untied:
        old = [v["row"] for v in sorted(b["versions"], key=lambda v: _old_key(b["bill"], v))]
        new = [v["row"] for v in sorted(b["versions"], key=lambda v: _key(b["bill"], v))]
        assert old == new, b["bill"]
        moved_key += any(_key(b["bill"], v) != _old_key(b["bill"], v) for v in b["versions"])
    assert moved_key == 129


def _versions(bill_ident, notes):
    out = []
    for b in MICHIGAN:
        if b["bill"] == bill_ident and {v["note"] for v in b["versions"]} >= set(notes):
            out.append(b)
    return out


@pytest.mark.parametrize(
    "bill, notes, latest",
    [
        ("SB 947", {"Senate Concurred Bill", "Public Act"}, "Public Act"),  # Senate bill: the Public Act is the law
        ("HB 5485", {"House Concurred Bill", "Public Act"}, "Public Act"),
        ("HB 4576", {"As Passed by the House", "As Passed by the Senate"}, "As Passed by the Senate"),  # House bill: Senate paper is later
        ("SCR 5", {"As Adopted by the House", "As Adopted by the Senate"}, "As Adopted by the House"),  # Senate resolution: House adoption is later
    ],
)
def test_the_spot_checks_pick_the_right_paper_in_both_read_orders(bill, notes, latest):
    found = _versions(bill, notes)
    assert found, bill
    for b in found:
        for rows in (b["versions"], b["versions"][::-1]):
            assert sorted(rows, key=lambda v: _key(b["bill"], v))[-1]["note"] == latest
        # and the old key picked the other one when read backwards
        assert sorted(b["versions"][::-1], key=lambda v: _old_key(b["bill"], v))[-1]["note"] != latest


def test_the_rule_is_michigans_alone():
    for state in ("Ohio", "Minnesota", "Wisconsin", None):
        assert version_sort_key("Public Act", "", [], "house", state) == (STAGE_ENACTED, "", 0.0, 0)
        assert version_sort_key("As Passed by the Senate", "", [], "house", state) == (STAGE_CHAMBER_PASSAGE, "", 0.25, 0)


def test_no_other_state_changes():
    assert len(OTHER) == 88436
    assert len({row[0] for row in OTHER}) == 51
    assert all(row[0] != "Michigan" for row in OTHER)
    for state, note, origin, before in OTHER:
        if state in RULE_STATES:  # each rule state's own tests cover its own keys
            continue
        assert list(version_sort_key(note, "", [], origin, state)) == before, (state, note, origin)
