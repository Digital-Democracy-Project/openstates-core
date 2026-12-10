"""OPEN-1533: Iowa's governor's signed copy ("Signed Enrolled Bill (PDF)": the transmittal letter, then the enrolled
bill) is not a version when its bill also has "Enrolled with Governor's Action" (the same bill text alone); where only one
of the two exists it stays a version. By version name only (`ddp_states/ia.py NOT_A_VERSION_WHEN_SIBLING`, read by core's
`is_procedural_document` / `is_bill_version` through `sibling_notes`), so no other Iowa paper, amendment paper or other
state moves.

The fixture is SF 2467 (2026) as stored on the Mac replica (2026-12-10): the Signed paper (3,848 characters, opening with
the Governor's letter) and the Enrolled with Governor's Action paper (611 characters), whole. The Introduced paper of the
chain test is the same bill text with one line changed (written for this test; the replica's is not needed for the rule).
"""

import json
import pathlib
import types

import pytest

from openstates.cli.text_extract import recomputed_diffs_for_documents
from openstates.utils.version_ordering import is_bill_version, is_procedural_document

FIXTURE = json.loads(
    (
        pathlib.Path(__file__).parent
        / "fixtures"
        / "ia_sf2467_signed_enrolled_open1533.json"
    ).read_text()
)
SIGNED = "Signed Enrolled Bill (PDF)"
EWGA = "Enrolled with Governor's Action"


def test_the_fixture_is_the_real_pair():
    assert "I hereby transmit" in FIXTURE["signed"] and len(FIXTURE["signed"]) == 3848
    assert "I hereby transmit" not in FIXTURE["enrolled_with_governors_action"]
    assert len(FIXTURE["enrolled_with_governors_action"]) == 611


def test_signed_is_not_a_version_when_the_bill_also_has_enrolled_with_governors_action():
    assert (
        is_bill_version("Iowa", SIGNED, sibling_notes={"Introduced", SIGNED, EWGA})
        is False
    )
    assert is_procedural_document("Iowa", SIGNED, {SIGNED, EWGA}) is True


def test_enrolled_with_governors_action_is_kept_beside_the_signed_paper():
    assert (
        is_bill_version("Iowa", EWGA, sibling_notes={"Introduced", SIGNED, EWGA})
        is True
    )


def test_signed_alone_stays_a_version():
    assert is_bill_version("Iowa", SIGNED, sibling_notes={"Introduced", SIGNED}) is True
    assert (
        is_bill_version("Iowa", SIGNED) is True
    )  # a caller with no siblings keeps the note-only answer
    assert is_bill_version("Iowa", SIGNED, sibling_notes=set()) is True


def test_enrolled_with_governors_action_alone_stays_a_version():
    assert is_bill_version("Iowa", EWGA, sibling_notes={"Introduced", EWGA}) is True


@pytest.mark.parametrize(
    "note",
    [
        "Introduced",
        "Reprinted",
        "Enrolled",
        "Prefiled",
        "Amendment H-1153",
        "Amendment S-3004",
    ],
)
def test_no_other_iowa_paper_moves(note):
    assert is_bill_version("Iowa", note, sibling_notes={note, SIGNED, EWGA}) is True


def test_amendment_papers_are_judged_by_their_text_as_before():
    text = "Amend House File 583 as follows:\n1. Page 4, by striking lines 23 and 24."
    assert (
        is_bill_version(
            "Iowa", "Amendment H-8031", raw_text=text, sibling_notes={SIGNED, EWGA}
        )
        is False
    )
    assert (
        is_bill_version("Iowa", "Amendment H-8031", sibling_notes={SIGNED, EWGA})
        is True
    )


@pytest.mark.parametrize(
    "state", ["Virginia", "Florida", "Texas", "Georgia", "Michigan"]
)
def test_another_state_with_the_same_names_is_unchanged(state):
    assert is_bill_version(state, SIGNED, sibling_notes={SIGNED, EWGA}) is True


def _doc(i, note, text, url):
    return types.SimpleNamespace(
        id=i,
        version_note=note,
        version_date="",
        media_type="application/pdf",
        source_url=url,
        is_error=False,
        raw_text=text,
        diff_from_previous_version=None,
        diff_baseline_id=None,
    )


def _chain(notes):
    ewga = FIXTURE["enrolled_with_governors_action"]
    texts = {
        "Introduced": ewga.replace("Section 1", "Section 1.", 1)
        if "Section 1" in ewga
        else ewga + "\nx",
        SIGNED: FIXTURE["signed"],
        EWGA: ewga,
    }
    urls = {
        "Introduced": "SF2467_I.pdf",
        SIGNED: "SF2467_signed.pdf",
        EWGA: "SF2467_E.pdf",
    }
    docs = [_doc(i, n, texts[n], urls[n]) for i, n in enumerate(notes, 1)]
    result = recomputed_diffs_for_documents(
        docs, jurisdiction_name="Iowa", is_bill=True, bill_identifier="SF 2467"
    )
    return {
        d.version_note: (b.version_note if b else None) for d, b in result["baselines"]
    }


def test_with_both_papers_enrolled_is_compared_with_the_introduced_text_and_signed_takes_no_comparison():
    baselines = _chain(["Introduced", SIGNED, EWGA])
    assert baselines[SIGNED] is None
    assert (
        baselines[EWGA] == "Introduced"
    )  # it was "Signed Enrolled Bill (PDF)": the whole letter deleted


def test_with_the_signed_paper_alone_it_stays_in_the_chain():
    assert _chain(["Introduced", SIGNED])[SIGNED] == "Introduced"


def test_with_enrolled_alone_it_is_compared_with_the_introduced_text():
    assert _chain(["Introduced", EWGA])[EWGA] == "Introduced"
