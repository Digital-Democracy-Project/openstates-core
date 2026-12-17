"""OPEN-1477: South Carolina's renamed latest-text note "Current" is the current-text kind (as Tennessee's "Current
Version"); "Filed" keeps working during the transition."""

import itertools
from types import SimpleNamespace

import pytest  # type: ignore

from openstates.ddp_states import sc
from openstates.utils.version_ordering import (
    LINEAGE_EXCLUDED_STAGES,
    STAGE_CURRENT_TEXT,
    STAGE_INTRODUCED,
    STAGE_UNKNOWN,
    note_stage,
    version_sort_key,
    version_stage,
)

SC = "South Carolina"
FIRST = "\n\nA bill\n\nTO AMEND ACT 843 OF 1952, AS AMENDED, RELATING TO THE LEE COUNTY BOARD OF EDUCATION\n\n"
REPORT = "Indicates Matter Stricken\nIndicates New Matter\n\nCommittee Report\n\nMay 6, 2026\n\n \n\nH. 5653\n\nA bill\n\nTO AMEND"
PRINTINGS = [("05/05/2026", FIRST), ("05/06/2026", REPORT), ("05/06/2026-A", REPORT + " second")]


def test_note_date_gives_current_the_date_filed_has():
    assert sc.note_date("Current") == "9999-12-31" == sc.note_date("Filed")
    assert sc.note_date("current") is None and sc.note_date("Current Version") is None


def test_current_is_the_current_text_stage_not_introduced():
    assert note_stage("Current")[0] == STAGE_UNKNOWN  # the generic reading is not changed, so \bfiled\b cannot catch it
    assert version_stage(SC, "Current") == (STAGE_CURRENT_TEXT, 0.0)
    assert version_stage(SC, "Current", REPORT) == (STAGE_CURRENT_TEXT, 0.0)  # the page's heading is not read
    assert version_stage(SC, "Current")[0] != STAGE_INTRODUCED
    assert STAGE_CURRENT_TEXT in LINEAGE_EXCLUDED_STAGES  # outside the comparison chain


def test_filed_is_exactly_as_before():
    assert version_stage(SC, "Filed", REPORT) == note_stage("Filed")
    assert version_stage(SC, "Filed")[0] == STAGE_INTRODUCED
    assert version_sort_key("Filed", "", [], None, SC, None)[0] == "9999-12-31"


@pytest.mark.parametrize("note", ["current", "Current Version", "Currently", " Current"])
def test_only_the_exact_note(note):
    assert version_stage(SC, note)[0] == STAGE_UNKNOWN


@pytest.mark.parametrize("name", ["Texas", "Iowa", "Alabama", "Tennessee", None])
def test_another_state_reads_current_as_before(name):
    assert version_stage(name, "Current") == note_stage("Current")


def _rank(pairs):
    return sorted(pairs, key=lambda nt: version_sort_key(nt[0], "", [], None, SC, nt[1]))


def test_current_sorts_after_every_dated_printing_whatever_the_stored_order():
    expected = [n for n, _ in PRINTINGS] + ["Current"]
    for perm in itertools.permutations(PRINTINGS + [("Current", REPORT)]):
        assert [n for n, _ in _rank(perm)] == expected


def test_during_the_transition_current_is_the_latest_after_filed():
    rows = PRINTINGS + [("Filed", REPORT), ("Current", REPORT)]
    for perm in itertools.permutations(rows):
        assert [n for n, _ in _rank(perm)][-2:] == ["Filed", "Current"]


def _doc(i, note, text):
    return SimpleNamespace(
        id=i, version_note=note, version_date="", source_url=f"https://www.scstatehouse.gov/x/5653_{i}.htm",
        media_type="text/html", raw_text=text, is_error=False, diff_from_previous_version=None,
    )


def _baselines(pairs):
    from openstates.cli.text_extract import recomputed_diffs_for_documents

    docs = [_doc(i, n, t) for i, (n, t) in enumerate(pairs, start=1)]
    result = recomputed_diffs_for_documents(docs, jurisdiction_name=SC, is_bill=True, bill_identifier="H 5653")
    return {d.version_note: b.version_note if b else None for d, b in result["baselines"]}


def test_current_is_outside_the_comparison_chain():
    baseline_of = _baselines(list(reversed(PRINTINGS + [("Current", REPORT + " newer")])))
    assert baseline_of["05/05/2026"] is None and baseline_of["05/06/2026-A"] == "05/06/2026"
    assert baseline_of.get("Current") is None  # no comparison from the printings to it
    assert "Current" not in baseline_of.values()  # and none from it


def test_transition_filed_stays_in_the_chain_current_stays_out():
    baseline_of = _baselines(PRINTINGS + [("Filed", REPORT), ("Current", REPORT)])
    assert baseline_of["Filed"] == "05/06/2026-A"
    assert baseline_of.get("Current") is None
    assert "Current" not in baseline_of.values()
