"""
OPEN-1816: a Vermont "(Official)" print is not a bill version when its "(Unofficial)" twin is on the same bill
(`ddp_states/vt.py` `NOT_A_VERSION_WHEN_SIBLING`, read by `version_ordering.is_bill_version` through `sibling_notes`).

The Official PDF is the introduced bill with each superseded passage struck out by drawn lines, then the unnumbered
replacement; the reader keeps the numbered (struck) lines and drops the replacement, so the stored Official text is the
wrong text. The Unofficial Word copy is the text as passed. Iowa's OPEN-1533 mechanism: by version name only.

The fixture `fixtures/open1816_vt_official_unofficial.json.gz` was read on the Mac replica (2026-12-23, select only):
  * `bills`: every Vermont bill holding an "(Official)" or "(Unofficial)" paper: its notes, the stored word count of each
    paper and the stored `is_bill_version` flag.
  * `vt_keys_before_373`: the sort key core main before OPEN-1808 / #373 (10e36a48) gave every distinct Vermont note,
    for a house, a senate and no origin; `vt_keys`: the same with #373 merged (d4e4da6a), which this change leaves alone.
  * `other`: up to two versions of every note shape of every other jurisdiction, with the notes of its bill and the
    answer `is_bill_version` gave on core main.
"""
import gzip
import json
import os

import pytest

from openstates.ddp_states import vt
from openstates.utils.version_ordering import (
    is_bill_version,
    STAGE_UNKNOWN,
    is_procedural_document,
    origin_chamber,
    version_sort_key,
    version_stage,
)

_HERE = os.path.join(os.path.dirname(__file__), "fixtures")
with gzip.open(os.path.join(_HERE, "open1816_vt_official_unofficial.json.gz"), "rt") as _f:
    _DATA = json.load(_f)
BILLS = _DATA["bills"]
OTHER = _DATA["other"]
VT_KEYS = _DATA["vt_keys"]
VT_KEYS_BEFORE_373 = _DATA["vt_keys_before_373"]
STEMS = (
    "As Passed by Both House and Senate",
    "As Passed By the House",
    "As Passed By the Senate",
    "Senate Proposal of Amendment",
    "House Proposal of Amendment",
)


def _bill(ident):
    (b,) = [b for b in BILLS if b["bill"] == ident and "As Introduced" in b["notes"]]
    return b


def _versions(bill):
    return {n: is_bill_version("Vermont", n, sibling_notes=bill["notes"]) for n in bill["notes"]}


def test_rule_table_is_the_five_stems_exactly():
    assert len(vt.NOT_A_VERSION_WHEN_SIBLING) == 10
    for stem in STEMS:
        assert vt.NOT_A_VERSION_WHEN_SIBLING[f"{stem} (Official)"] == f"{stem} (Unofficial)"


def test_fixture_counts_are_the_replica_counts():
    docs = [(b, n) for b in BILLS for n in b["notes"]]
    official = [(b, n) for b, n in docs if n.endswith("(Official)")]
    assert len(official) == 1013
    assert sum(1 for b, n in docs if n.endswith("(Unofficial)")) == 610
    twinned = [(b, n) for b, n in official if n.replace("(Official)", "(Unofficial)") in b["notes"]]
    assert len(twinned) == 609
    assert sorted({n for b, n in official if (b, n) not in twinned}) == [
        "As Adopted By the House (Official)",
        "As Adopted By the Senate (Official)",
    ]


def test_every_twinned_official_is_not_a_version_and_nothing_else_moves():
    off = kept_off = unoff = 0
    for b in BILLS:
        for n, answer in _versions(b).items():
            twinned = n.endswith("(Official)") and n.replace("(Official)", "(Unofficial)") in b["notes"]
            assert answer is (b["stored_flag"][n] and not twinned), (b["bill"], n)
            off += twinned
            kept_off += n.endswith("(Official)") and not twinned
            unoff += n.endswith("(Unofficial)")
    assert (off, kept_off, unoff) == (609, 404, 610)


def test_the_unofficial_twin_is_kept_beside_its_official():
    b = _bill("S 230")
    assert is_bill_version("Vermont", "As Passed by Both House and Senate (Unofficial)", sibling_notes=b["notes"]) is True
    assert is_bill_version("Vermont", "As Passed by Both House and Senate (Official)", sibling_notes=b["notes"]) is False


@pytest.mark.parametrize("ident", ["S 230", "S 138", "H 674"])
def test_spot_checks_lose_the_struck_text(ident):
    """The three bills of the ticket: the Official paper stored far fewer words than its Unofficial twin."""
    b = _bill(ident)
    twins = [n for n in b["notes"] if n.endswith("(Official)") and n.replace("(Official)", "(Unofficial)") in b["notes"]]
    assert twins
    lost = [n for n in twins if b["words"][n] < 0.8 * b["words"][n.replace("(Official)", "(Unofficial)")]]
    assert lost, ident
    for n in twins:
        assert is_bill_version("Vermont", n, sibling_notes=b["notes"]) is False
    if ident == "S 230":  # whitespace-split words of the stored texts (the ticket counted 342 and 925 another way)
        assert b["words"]["As Passed by Both House and Senate (Official)"] == 423
        assert b["words"]["As Passed by Both House and Senate (Unofficial)"] == 1110


def test_official_with_no_twin_stays_a_version():
    for note in ("As Adopted By the House (Official)", "As Adopted By the Senate (Official)"):
        assert is_bill_version("Vermont", note, sibling_notes={"As Introduced", note, "As Adopted"}) is True
    # a stem's Official alone, no twin on the bill
    for stem in STEMS:
        n = f"{stem} (Official)"
        assert is_bill_version("Vermont", n, sibling_notes={"As Introduced", n}) is True
        assert is_bill_version("Vermont", n, sibling_notes=set()) is True
        assert is_bill_version("Vermont", n) is True  # a caller with no siblings keeps the note-only answer


def test_a_twin_of_another_stage_does_not_count():
    notes = {"As Introduced", "As Passed By the House (Official)", "As Passed By the Senate (Unofficial)"}
    assert is_bill_version("Vermont", "As Passed By the House (Official)", sibling_notes=notes) is True


def test_unofficial_alone_stays_a_version():
    n = "House Proposal of Amendment (Unofficial)"
    assert is_bill_version("Vermont", n, sibling_notes={n}) is True


def test_the_link_text_the_scraper_may_add_is_matched_too():
    off = "As Passed By the House (OfficialOpens in a new window)"
    un = "As Passed By the House (UnofficialOpens in a new window)"
    assert is_procedural_document("Vermont", off, {off, un}) is True
    assert is_procedural_document("Vermont", un, {off, un}) is False


def test_the_sort_key_of_every_vermont_note_is_unchanged():
    for note, by_origin in VT_KEYS.items():
        for origin, old in by_origin.items():
            assert list(version_sort_key(note, "", [], None if origin == "None" else origin, "Vermont")) == old, (note, origin)


def test_act_summary_is_still_procedural():
    assert is_bill_version("Vermont", "Act Summary", sibling_notes={"Act Summary"}) is False


@pytest.mark.parametrize("state", ["Iowa", "Michigan", "Ohio", "Virginia", "Massachusetts", "Minnesota"])
def test_another_state_with_the_same_names_is_unchanged(state):
    n = "As Passed By the House (Official)"
    assert is_bill_version(state, n, sibling_notes={n, "As Passed By the House (Unofficial)"}) is True


def test_no_other_jurisdictions_answer_changes():
    checked = 0
    for o in OTHER:
        assert is_bill_version(o["state"], o["note"], sibling_notes=o["siblings"]) is o["expected"], o
        checked += 1
    assert checked > 1000


def _tops(bill, *, with_rule, keys=None):
    keys = keys or VT_KEYS_BEFORE_373
    """The notes holding the top sort key among the bill's versions api-v3 would read (stage known, not flagged)."""
    ident = bill["bill"]
    origin = origin_chamber(ident)
    kept = []
    for n in bill["notes"]:
        if version_stage("Vermont", n)[0] == STAGE_UNKNOWN or not bill["stored_flag"][n]:
            continue
        if with_rule and not is_bill_version("Vermont", n, sibling_notes=bill["notes"]):
            continue
        kept.append((tuple(keys[n][str(origin)]), n))
    top = max(k for k, _ in kept)
    return sorted(n for k, n in kept if k == top)


def test_the_57_tied_bills_lose_their_official_paper_from_the_top():
    tied = [b for b in BILLS if len(_tops(b, with_rule=False)) > 1]
    assert len(tied) == 57
    still_tied = []
    for b in tied:
        after = _tops(b, with_rule=True)
        assert after and not any(n.endswith("(Official)") for n in after), b["bill"]
        if len(after) > 1:
            still_tied.append(b["bill"])
    # the 13 left are a "Both" paper against a one-chamber Unofficial paper: ordered by core #373, not by this rule
    assert len(still_tied) == 13
    for ident in still_tied:
        (b,) = [b for b in tied if b["bill"] == ident]
        assert "As Passed by Both House and Senate (Unofficial)" in _tops(b, with_rule=True)


def test_s138_has_one_top_the_unofficial_senate_paper():
    assert _tops(_bill("S 138"), with_rule=False) == [
        "As Passed By the Senate (Official)",
        "As Passed By the Senate (Unofficial)",
    ]
    assert _tops(_bill("S 138"), with_rule=True) == ["As Passed By the Senate (Unofficial)"]


@pytest.mark.parametrize("ident", ["S 230", "H 674"])
def test_s230_and_h674_tops_are_unofficial_only(ident):
    assert any(n.endswith("(Official)") for n in _tops(_bill(ident), with_rule=False))
    after = _tops(_bill(ident), with_rule=True)
    assert "As Passed by Both House and Senate (Unofficial)" in after
    assert all(n.endswith("(Unofficial)") for n in after)


def test_with_373_merged_no_bill_ties_at_the_top_and_this_rule_changes_no_latest():
    """Composition with #373 (Unofficial over Official, both-chambers after one): its keys already leave no tied top
    for these 652 bills, and dropping the twinned Official papers moves no top (the Official one was already below)."""
    for b in BILLS:
        without = _tops(b, with_rule=False, keys=VT_KEYS)
        with_rule = _tops(b, with_rule=True, keys=VT_KEYS)
        assert len(without) == 1 and with_rule == without, b["bill"]
