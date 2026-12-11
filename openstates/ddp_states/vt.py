"""
Vermont's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Not a bill version (OPEN-1491) ────────────────────────────────────────────────────────────────────────────────────

# "Act Summary" (ACT<N> Act Summary.pdf, one beside each "As Enacted"; 191 on the Mac replica, 2026-12-10): the Office
# of Legislative Counsel's summary of the act ("This act summary is provided for the convenience of the public ... It
# is not intended to aid in the interpretation of legislation"; read for H.2 / Act 4), not the bill's text, so it takes
# no diff and is no baseline for the next version. The scraper leaves "Opens in a new window" on the end of every note
# (see note_stage()'s Vermont block), so the pattern allows it. Its stage (just after "As Enacted") is note_stage's.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(r"\Aact summary(?:opens in a new window)?\Z", re.IGNORECASE)

# ── Action labels (OPEN-1548) ────────────────────────────────────────────────────────────────────────────────────────

# A chamber's floor passage is stored as "Read third time and passed" (House, 163 lines on the Mac replica, 2026-12-10)
# or "Read 3rd time & passed" (Senate, 76), labelled only `reading-3`: the scraper gives `passage` from the legislature's
# own keywords, and these lines carry none. So the first `passage` on a bill is often a later line, by the other chamber
# ("Rules suspended & messaged to House forthwith", "Senate Message: Passed in concurrence"), and DDP's stage reader
# (ddp-broker-py `bill_stage`) reads Passed both chambers with no Passed one chamber before it. Replayed on all 1,719
# bills of 2025-2026: passed_both_without_passed_one 63 -> 5 and first_passage_not_by_origin_chamber 63 -> 5; 38 bills
# move up (24 Introduced and 14 In committee -> Passed one chamber), none moves down.
# Left as stored, on purpose: the concurrence lines ("Read 3rd time & passed in concurrence [with proposal of
# amendment]", "Senate Message: Passed in concurrence with proposal of amendment"): tagging only those made the counts
# 164 / 164, because the other chamber's concurrence became the first passage. The 5 bills still counted and 27 of the
# 29 bills with no mapped action are resolutions whose adoption is untagged ("Adopted by Senate", "Read and adopted"):
# a judgement call on resolutions, not made here.
_THIRD_READING_PASSED = re.compile(r"^\s*(?:Read third time and passed|Read 3rd time & passed)\s*$", re.IGNORECASE)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` added to "Read third time and passed" / "Read 3rd time & passed" (its other labels
    stay), every other action as given."""
    labels = list(classification)
    if _THIRD_READING_PASSED.match(description or "") and "passage" not in labels:
        labels.append("passage")
    return labels


# ── Reader choice (OPEN-1072; adds Vermont's `text/html` entry, which upstream does not have) ────────────────────────


def readers():
    """Vermont's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # The probe's gate C (2026-10-31, 10 bills) found a `text/html` link that upstream's table does not list. Every
    # bill VERSION is a PDF (34 of 34). The only `text/html` links are DOCUMENT links, not bill text: "Witness List"
    # and "Committee Meetings" (10 each on the sample) and "Conference Committee Members" (the scraper adds it when a
    # bill has conferees; none on the sample). The archive reads a bill's versions only, never `bill.documents`, so no
    # such page is fetched whatever this says. The entry is there so gate C sees the media type as decided (as
    # Colorado's, South Dakota's and Ohio's are). The PDF entry is upstream's, unchanged.
    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": DoNotDownload}
