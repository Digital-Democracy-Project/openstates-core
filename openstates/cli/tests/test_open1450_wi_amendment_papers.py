"""OPEN-1450: Wisconsin's plain "Senate Amendment N" / "Assembly Amendment N" papers are lists of line edits
("At the locations indicated, amend the bill as follows:"), not bill texts, so they are not versions; the Substitute
Amendments (full replacement texts), "Bill Text", enrolled texts and resolutions stay versions. The text decides
(`ddp_states/wi.py AMENDMENT_TEXT_OPENING`, with core's `is_amendment_text`, OPEN-564), as for Georgia (OPEN-959).

The fixture is the opening 700 characters of real documents of the Mac replica (2026-12-09): 19 amendment papers (every
"amend the amendment" paper of the 7, and up to 3 of each chamber and target) and 24 other versions (3 of each note).
"""

import json
import re
import pathlib

import pytest

from openstates.utils.version_ordering import is_amendment_text, is_bill_version

PAPERS = json.loads(
    (
        pathlib.Path(__file__).parent / "fixtures" / "wi_amendment_papers_open1450.json"
    ).read_text()
)
AMENDMENTS = PAPERS["amendment_papers"]


def _label(p):
    return f"{p['identifier']} {p['session']} {p['note']}"


def test_the_fixture_has_both_chambers_and_every_target():
    assert {p["note"].split()[0] for p in AMENDMENTS} == {"Senate", "Assembly"}
    targets = {
        re.search(r"amend\s+the\s+(\w+)", p["text"]).group(1) for p in AMENDMENTS
    }
    assert targets == {
        "bill",
        "substitute",
        "amendment",
    }  # no "amend the resolution" paper is on the replica
    assert sum(1 for p in AMENDMENTS if "amend the amendment" in p["text"]) == 7


@pytest.mark.parametrize("paper", AMENDMENTS, ids=_label)
def test_line_edit_amendment_papers_are_not_versions(paper):
    assert is_amendment_text("Wisconsin", paper["text"]) is True
    assert is_bill_version("Wisconsin", paper["note"], raw_text=paper["text"]) is False


@pytest.mark.parametrize("paper", PAPERS["other_versions"], ids=_label)
def test_every_other_wisconsin_version_stays_a_version(paper):
    assert is_bill_version("Wisconsin", paper["note"], raw_text=paper["text"]) is True


def test_substitute_amendments_are_in_the_stay_group():
    notes = {p["note"].rsplit(" ", 1)[0] for p in PAPERS["other_versions"]}
    assert {"Assembly Substitute Amendment", "Senate Substitute Amendment"} <= notes


def test_a_paper_holding_an_enacting_clause_is_a_version_and_a_note_alone_never_flags():
    text = (
        AMENDMENTS[0]["text"]
        + "\nSECTION 1. The people of the state of Wisconsin, represented in senate and assembly,"
        + " do enact as follows:\nBe it enacted"
    )
    assert is_bill_version("Wisconsin", "Senate Amendment 1", raw_text=text) is True
    assert is_bill_version("Wisconsin", "Senate Amendment 1") is True
    assert is_bill_version("Wisconsin", "Senate Amendment 1", raw_text="") is True


def test_the_opening_is_read_only_near_the_top_and_other_states_are_unchanged():
    buried = (
        "\n".join(["- 2026 LEGISLATURE", "Relating to: x", "AN ACT", "more"])
        + "\n"
        + AMENDMENTS[0]["text"]
    )
    assert is_amendment_text("Wisconsin", buried) is False
    for state in ("Illinois", "Florida", "Texas", "Michigan", "Minnesota"):
        assert is_amendment_text(state, AMENDMENTS[0]["text"]) is False


def test_an_amendment_to_a_resolution_and_a_wrapped_target_are_flagged_too():
    header = "- 2026 LEGISLATURE                         LRBa0001/1\n"
    for target in (
        "resolution",
        "substitute\namendment",
        "bill, as shown by Assembly Substitute\nAmendment 1,",
    ):
        text = (
            header
            + f"At the locations indicated, amend the {target} as follows:\n1. Page 1, line 3: delete “a”.\n"
        )
        assert is_amendment_text("Wisconsin", text) is True, target
    assert (
        is_amendment_text(
            "Wisconsin",
            header + "At the locations indicated, amend the section as follows:",
        )
        is False
    )
