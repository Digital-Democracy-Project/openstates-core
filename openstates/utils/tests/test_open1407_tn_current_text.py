"""OPEN-1407: Tennessee's "Current Version" is the explicit current-text kind (a stage for the Stage 3 gate), decided in
Tennessee's own file (`openstates/ddp_states/tn.py`), and no other state's reading changes."""

import itertools
import pathlib
import re
from types import SimpleNamespace

import pytest  # type: ignore

from openstates.ddp_states import state_values_by_name
from openstates.metadata import STATES_BY_NAME
from openstates.utils.version_ordering import (
    LINEAGE_EXCLUDED_STAGES,
    STAGE_AMENDMENT,
    STAGE_CURRENT_TEXT,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

TN = "Tennessee"
# The two shapes the Tennessee scraper stores (scrapers/tn/bills.py): all 53 stored versions of session 115 (read on the Mac
# replica 2026-12-08) are the first; amendments are "Amendment <label>" (real labels from the saved 114th-GA pages).
STORED_TN_NOTES = ["Current Version"] * 53
AMENDMENTS = ["Amendment HA6031", "Amendment HA6032", "Amendment SA0017"]

# The Connecticut names the sweep below reaches (they come from test_open1517_ct_versions.py and test_open1658_ct_file_no_order.py), each of which moves from
# note_stage's reading: all but "Governor's Bill" (final passage -> introduced) had no stage. Real stored CT names or
# their shapes (Mac replica, 2026-12-10).
CT_SWEEP_MOVED = [
    'APP House Favorable Resolution',
    'APP Joint Favorable',
    'APP Senate Favorable Resolution',
    'Committee Bill',
    'ED Joint Favorable Change of Reference',
    'File No. 1',
    'File No. 278',
    'File No. 400',
    'File No. 673',
    'File No. 709',
    'File No. 727',
    'File No. 745',
    'File No. 758',
    'File No. 761',
    'File No. 84',
    'File No. 9',
    'File No. 999',
    'GAE Joint Favorable',
    'GOS Joint Favorable',
    'GOS Joint Favorable Resolution',
    "Governor's Bill",
    'HS Joint Favorable',
    'House Constitutional Resolution',
    'House Joint Nomination',
    'House Joint Resolution',
    'House Nomination',
    'House Resolution',
    'JUD Joint Favorable',
    'Joint Convention Resolution',
    'New Bill',
    'PD Joint Favorable',
    'Proposed Bill',
    'Raised Bill',
    'Senate Constitutional Resolution',
    'Senate Joint Nomination',
    'Senate Joint Resolution',
    'Senate Nomination',
    'Senate Resolution',
    'Special Act No. 26-1',
    'Special Act No. 26-14',
    'Special Act No. 26-34',
    'TRA Joint Favorable',
]


def test_tennessee_is_a_state_name_the_rule_is_keyed_by():
    assert TN in {s.name for s in STATES_BY_NAME.values()}


def test_all_53_stored_tennessee_versions_have_a_stage_where_none_had_one():
    assert [note_stage(n)[0] for n in STORED_TN_NOTES] == [STAGE_UNKNOWN] * 53  # before: the core reading, still true
    assert [version_stage(TN, n) for n in STORED_TN_NOTES] == [(STAGE_CURRENT_TEXT, 0.0)] * 53
    assert STAGE_CURRENT_TEXT != STAGE_UNKNOWN  # what the gate counts as "no stage"


@pytest.mark.parametrize("note", AMENDMENTS)
def test_tennessee_amendments_keep_their_amendment_stage(note):
    assert version_stage(TN, note)[0] == STAGE_AMENDMENT == note_stage(note)[0]


@pytest.mark.parametrize(
    "note", ["current version", "Current Version ", " Current Version", "Current", "Current Version 2", "Latest Version"]
)
def test_only_the_exact_note_is_the_current_text_kind(note):
    assert version_stage(TN, note)[0] == STAGE_UNKNOWN


def test_note_stage_itself_is_unchanged_for_the_note():
    # the rule is a state's, not the note's: the stateless reading (api-v3's, the Kentucky test's) says what it said
    assert note_stage("Current Version") == (STAGE_UNKNOWN, 0.0)


@pytest.mark.parametrize("name", sorted(s.name for s in STATES_BY_NAME.values() if s.name != TN))
def test_another_states_current_version_is_still_unknown(name):
    assert version_stage(name, "Current Version") == (STAGE_UNKNOWN, 0.0)
    assert version_stage(name, "Current Version")[0] not in {STAGE_CURRENT_TEXT}


def test_no_state_but_tennessee_changes_for_any_note_the_existing_tests_name():
    """Every quoted string in the existing note_stage / version-order tests, read for every state: only (Tennessee,
    "Current Version") differs from note_stage, and (Indiana, each of its committee-report names, OPEN-1514)."""
    tests_dir = pathlib.Path(__file__).parent
    notes = set()
    for path in tests_dir.glob("test_*.py"):
        if path.name == pathlib.Path(__file__).name:
            continue
        notes.update(re.findall(r'"([^"\n]{1,80})"', path.read_text()))
    notes.add("Current Version")
    assert len(notes) > 1500  # a positive control: the sweep read the real tests
    differing = {
        (name, note)
        for note in notes
        for name in [s.name for s in STATES_BY_NAME.values()]
        if version_stage(name, note) != note_stage(note)
    }
    indiana = {("Indiana", note) for note in state_values_by_name("AMENDMENT_STAGE_NOTES")["Indiana"] if note in notes}
    assert indiana  # the other tests name them
    # Connecticut's own names have a stage of their own (OPEN-1517): the ones the sweep reaches are listed, each checked
    # by hand against its link (CT_SWEEP_MOVED); test_open1517_ct_versions.py pins every rule
    connecticut = {(name, note) for name, note in differing if name == "Connecticut"}
    assert connecticut == {("Connecticut", note) for note in CT_SWEEP_MOVED}
    # New York's bill-number names (OPEN-1529): any the sweep reaches must be a bare "S"/"A" number with at most one
    # capital letter that note_stage left unstaged; test_open1529_ny_versions.py pins every rule. Its resolution names
    # (OPEN-1586): a bare "B"/"C"/"E"/"J"/"K"/"R" number, unstaged by note_stage or (E, C) given a wrong stage by it;
    # test_open1586_ny_resolution_versions.py pins every rule
    new_york = {(name, note) for name, note in differing if name == "New York"}
    assert new_york  # a positive control: the other tests name some
    assert all(
        (re.fullmatch(r"[AS]\d+[A-Z]?", note) and note_stage(note)[0] == STAGE_UNKNOWN)
        or re.fullmatch(r"[BCEJKR][1-9][0-9]*", note)
        for _, note in new_york
    )
    # New Jersey's reprint names (OPEN-1535): any the sweep reaches must be a "Reprint [<word>] <date> <N>R" that
    # note_stage left unstaged; test_open1535_nj_versions.py pins every rule
    new_jersey = {(name, note) for name, note in differing if name == "New Jersey"}
    assert new_jersey  # a positive control: the other tests name some
    assert all(
        re.fullmatch(r"Reprint( [A-Za-z]+)? \d+/\d+/\d+ \d+R", note) and note_stage(note)[0] == STAGE_UNKNOWN
        for _, note in new_jersey
    )
    # D.C.'s "Signed Act" (OPEN-1562): the only name the sweep may reach for D.C., unstaged by note_stage;
    # test_open1562_dc_versions.py pins the rule
    dc = {(name, note) for name, note in differing if name == "District of Columbia"}
    assert dc == {("District of Columbia", "Signed Act")}
    assert note_stage("Signed Act")[0] == STAGE_UNKNOWN
    # Colorado's version names (OPEN-1560): any the sweep reaches must be one of its five names that note_stage left
    # unstaged; test_open1560_co_versions.py pins every rule
    colorado = {(name, note) for name, note in differing if name == "Colorado"}
    assert colorado  # a positive control: the other tests name some
    assert all(
        note in {"Revised", "Rerevised", "Final Act", "Resolution/Memorial", "Signed Act"}
        and note_stage(note)[0] == STAGE_UNKNOWN
        for _, note in colorado
    )
    # New Hampshire's "Version adopted by both bodies" (OPEN-1573): the only name the sweep may reach for New Hampshire,
    # unstaged by note_stage; test_open1573_nh_versions.py pins the rule
    nh = {(name, note) for name, note in differing if name == "New Hampshire"}
    assert nh == {("New Hampshire", "Version adopted by both bodies")}
    assert note_stage("Version adopted by both bodies")[0] == STAGE_UNKNOWN
    # Alaska's "(fld H)" / "(fld S)" copies (OPEN-1794): any the sweep reaches must be a bare bill name with only that note
    # that note_stage left unstaged; test_open1794_ak_fld_copies.py pins the rule
    alaska = {(name, note) for name, note in differing if name == "Alaska"}
    assert alaska  # a positive control: the other tests name some
    assert all(re.fullmatch(r"[A-Z]+ \d+\(fld [HS]\)", note) and note_stage(note)[0] == STAGE_UNKNOWN for _, note in alaska)
    assert differing - connecticut - new_york - new_jersey - colorado - dc - nh - alaska == {(TN, "Current Version"), ("South Carolina", "Current")} | indiana


@pytest.mark.parametrize("stored", list(itertools.permutations(["Amendment HA6031", "Current Version", "Amendment HA6032"])))
def test_current_text_sorts_after_the_amendments_whatever_the_stored_order(stored):
    ranked = sorted(stored, key=lambda n: version_sort_key(n, "", [], None, TN))
    assert ranked == ["Amendment HA6031", "Amendment HA6032", "Current Version"]


def _doc(i, note, text):
    return SimpleNamespace(
        id=i,
        version_note=note,
        version_date="",
        source_url=f"https://example.invalid/Bills/115/{i}.pdf",
        media_type="application/pdf",
        raw_text=text,
        is_error=False,
        diff_from_previous_version=None,
    )


BILL = "AN ACT to amend Tennessee Code Annotated.\nSECTION 1. Title 4 is amended.\nSECTION 2. Effective date."
AMEND_1 = "Amend Senate Bill 1 by deleting section 2.\n"
AMEND_2 = "Amend Senate Bill 1 by deleting section 2 and substituting.\n"
NOTES = [("Current Version", BILL), ("Amendment HA6031", AMEND_1), ("Amendment HA6032", AMEND_2)]


def _recompute(state, pairs):
    from openstates.cli.text_extract import recomputed_diffs_for_documents

    docs = [_doc(i, n, t) for i, (n, t) in enumerate(pairs, start=1)]
    result = recomputed_diffs_for_documents(docs, jurisdiction_name=state, is_bill=True, bill_identifier="SB 1")
    baseline = {d.version_note: b.version_note if b else None for d, b in result["baselines"]}
    return baseline, {d.version_note: diff for d, diff in result["changed"]}


@pytest.mark.parametrize("stored", list(itertools.permutations(NOTES)))
def test_current_text_makes_no_diff_pair_with_an_amendment_and_changes_nothing_stored(stored):
    """What recompute-diff-order does for a Tennessee bill with 'Current Version' + two amendments. 'Before' is the same
    bill read as Kentucky (where the note has no stage, the old code path for it): the pairs and the stored diffs must be
    identical, so a Tennessee recompute after this change rewrites nothing."""
    after_baseline, after_changed = _recompute(TN, stored)
    before_baseline, before_changed = _recompute("Kentucky", stored)
    assert after_baseline == before_baseline
    assert after_changed == before_changed
    assert after_baseline["Current Version"] is None  # no baseline of its own ...
    assert "Current Version" not in after_baseline.values()  # ... and it is nobody's baseline
    assert after_baseline["Amendment HA6032"] == "Amendment HA6031"  # amendments pair as they did


def test_current_text_alone_has_no_diff_and_no_change():
    baseline, changed = _recompute(TN, [("Current Version", BILL)])
    assert baseline == {"Current Version": None}
    assert changed == {}


def test_current_text_is_left_out_of_the_lineage_like_an_unknown_stage():
    assert LINEAGE_EXCLUDED_STAGES == {STAGE_UNKNOWN, STAGE_CURRENT_TEXT}
