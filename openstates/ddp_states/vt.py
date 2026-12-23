"""
Vermont's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

from openstates.ddp_states._stored_text import StoredTextShape, clean_lines

# ── Not a bill version (OPEN-1491) ────────────────────────────────────────────────────────────────────────────────────

# "Act Summary" (ACT<N> Act Summary.pdf, one beside each "As Enacted"; 191 on the Mac replica, 2026-12-10): the Office
# of Legislative Counsel's summary of the act ("This act summary is provided for the convenience of the public ... It
# is not intended to aid in the interpretation of legislation"; read for H.2 / Act 4), not the bill's text, so it takes
# no diff and is no baseline for the next version. The scraper leaves "Opens in a new window" on the end of every note
# (see note_stage()'s Vermont block), so the pattern allows it. Its stage (just after "As Enacted") is note_stage's.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(r"\Aact summary(?:opens in a new window)?\Z", re.IGNORECASE)

# ── Both chambers after one chamber, Unofficial over Official (OPEN-1808) ──────────────────────────────────────────────
# Vermont stores each paper twice, once as the legislature's own "(Official)" print and once as a consolidated reading
# copy "(Unofficial)", and `note_stage` gives both the same (stage, ordinal). "As Passed by Both House and Senate" also
# shares the stage and ordinal (CHAMBER_PASSAGE, 0.25) of "As Passed By the House|Senate". So 57 bills tied on every part
# of the sort key and "latest" followed row order (Mac replica, 2026-12-23): 44 hold only the two prints of one paper,
# 13 hold both prints of a one-chamber paper and both prints of the both-chambers paper.
#   * "As Passed by Both House and Senate" is final passage of the bill, so it ranks after a one-chamber paper (+0.05).
#   * The Unofficial print is the one that ranks later (+0.01 over its Official print). Ramon decided this on 2026-12-23
#     ("Unofficial wins, plus fix the reader"): the Unofficial print is the clean text as it passed, while the Official
#     print is the introduced bill struck through with the replacement text after it, and our reader (`extract_sometimes_
#     numbered_pdf`) keeps the struck numbered lines and drops the unnumbered replacement (S.230 stores 342 of 2,103 words).
#     Reading the Official print properly is OPEN-1816, not this rule.
# Both steps stay inside the gap to the neighbouring ordinals of the stage (0.0 adopted, 0.25 passed), and the stage is
# `note_stage`'s own, so versions that did not tie keep their order.
_VT_PRINT_RE = re.compile(r"\s*opens in a new window(?=\)?\Z)")
_VT_UNOFFICIAL_RE = re.compile(r"\(unofficial\)\Z")
_VT_BOTH_CHAMBERS_RE = re.compile(r"\Aas passed by both house and senate\b")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Vermont's (stage, ordinal) for `version_ordering.version_sort_key` for an "(Unofficial)" print or the
    both-chambers paper, or None to keep `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import note_stage

    name = _VT_PRINT_RE.sub("", note.strip().lower())
    unofficial = _VT_UNOFFICIAL_RE.search(name) is not None
    both = _VT_BOTH_CHAMBERS_RE.match(name) is not None
    if not (unofficial or both):
        return None
    stage, ordinal = note_stage(note)
    return (stage, ordinal + (0.05 if both else 0.0) + (0.01 if unofficial else 0.0))


# ── The "(Official)" print is not a version when its "(Unofficial)" twin exists (OPEN-1816) ───────────────────────────────
# Vermont posts most bill papers twice, "<stage> (Official)" (a PDF from the report software) and "<stage> (Unofficial)" (the
# clean Word text as it passed). The Official PDF is a marked-up history: the introduced bill with each superseded passage
# CROSSED OUT BY DRAWN LINES (the text layer shows no strike), then the replacement, unnumbered. `extract_sometimes_numbered_pdf`
# keeps only the numbered lines, so it stores the struck text and drops the replacement (S 230 passed both: 423 words stored; its
# Unofficial copy has 1,110, counted as whitespace-split words of the stored texts; the ticket's PDF count is 2,103). Read on the Mac replica (2026-12-23, `ddp_bill_version_document`, 1,718 bills):
# 609 of the 1,013 Official papers have an Unofficial twin on the same bill (same stage name; 204 "As Passed by Both House and
# Senate", 169 "As Passed By the House", 98 "Senate Proposal of Amendment", 79 "As Passed By the Senate", 59 "House Proposal of
# Amendment"); of those 609, the stored Official text is under 80% of its twin's words for 112 (under 50% for 39). The other 404 are
# resolutions' "As Adopted By the House|Senate (Official)" with no twin; 364 of them sit beside the plain "As Adopted" text and 362
# of the 364 hold 80% to 120% of its words, so they are not the lossy kind. So the Official paper is not a version of a bill that
# also has the Unofficial twin: it takes no diff and is no baseline (Iowa's OPEN-1533 mechanism, `NOT_A_VERSION_WHEN_SIBLING`,
# read by `version_ordering.is_procedural_document` through `sibling_notes`), and the document stays archived with its text. An
# Official paper with no twin (the 404 resolutions) stays a version, and so does the one "House Proposal of Amendment (Unofficial)" that has no Official.
# Exact names, built from the five stems; the scraper's hidden link text ("Opens in a new window", see note_stage()) is allowed
# inside the closing parenthesis as note_stage() allows it (this replica's notes carry none).
_TWINNED_STEMS = (
    "As Passed by Both House and Senate",
    "As Passed By the House",
    "As Passed By the Senate",
    "Senate Proposal of Amendment",
    "House Proposal of Amendment",
)
NOT_A_VERSION_WHEN_SIBLING = {
    f"{stem} (Official{tail})": f"{stem} (Unofficial{tail})"
    for stem in _TWINNED_STEMS
    for tail in ("", "Opens in a new window")
}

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
# a judgement call on resolutions, made in OPEN-1624 below.
_THIRD_READING_PASSED = re.compile(r"^\s*(?:Read third time and passed|Read 3rd time & passed)\s*$", re.IGNORECASE)

# OPEN-1624 (Ramon, 2026-12-12: whoever follows a resolution or concurrence is alerted as a bill's follower is): the
# adoption of a resolution is that chamber's passage. The stored wordings (Mac replica, 2026-12-12), all untagged:
#   House simple resolutions HR 1-12, 16, 17 (14): "Read and adopted" (7), "Adopted" (7), by the House.
#   Senate concurrent resolutions SCR 1-13 (13): "Adopted per Joint Rule 16b" (12) or "Adopted by Senate" (1), by the
#   Senate; then "Adopted in concurrence pursuant to Joint Rule 16b" (13), by the House.
# The stage rule reads `passage` by chamber against the origin chamber: an HR's adoption by its own chamber is Passed one
# chamber; an SCR is Passed one chamber when the Senate adopts and Passed both when the House concurs. Not tagged, on
# purpose: "House message: House adopted in concurrence" and "As adopted by Senate and House" (the clerk's notices of an
# adoption already tagged, stored under the origin chamber) and the House concurrent resolutions' own wordings, which
# OPEN-1633 below handles. SCR order caveat: on SCR 2, 3, 4, 5 and 12 the stored order puts the House's concurrence
# before the Senate's adoption, so they read Passed both with no Passed one before it (the order is the scraper's).
_RESOLUTION_ADOPTED = re.compile(
    r"^\s*(?:Read and adopted|Adopted|Adopted by Senate|Adopted per Joint Rule 16b"
    r"|Adopted in concurrence pursuant to Joint Rule 16b)\s*$",
    re.IGNORECASE,
)


# OPEN-1633 (Ramon, 2026-12-12: "Yes, move them to 'Passed both'"): a House concurrent resolution (HCR, 307 on the Mac
# replica, 306 with a closing line) is adopted by both chambers. Each carries three adoption lines (stored order, 298 HCRs):
# "Adopted in concurrence per Joint Rule 16b" (the Senate, stored under the Senate), "Senate Message: Adopted in
# concurrence" (tagged `passage`, stored under the House: Passed one chamber) and "Adopted pursuant to Joint Rule 16b"
# (the clerk's closing line, stored under the House). The closing line takes `concurrence`, which the stage rule reads as
# Passed both chambers whatever the chamber. Not the Senate's line: it is stored before the House's `passage`, so
# tagging it gives Passed both with no Passed one chamber before it (measured: 305 HCRs, so passed_both_without_passed_one
# 7 -> 312). On the closing line the same count is 7 -> 14: HCR 34-40 store the closing line first, then the Senate's,
# then the House message, so they too read Passed both with no Passed one before it (their final stage is right; the
# order is the scraper's, as for SCR 2, 3, 4, 5 and 12). The 307th HCR has no adoption line and stays Introduced. The simple
# resolutions' "Adopted" lines (OPEN-1624) and the Senate's line itself stay as they are.
_HCR_ADOPTED_BOTH = re.compile(r"^\s*Adopted pursuant to Joint Rule 16b\s*$", re.IGNORECASE)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` added to "Read third time and passed" / "Read 3rd time & passed" and to a
    resolution's adoption and `concurrence` added to an HCR's closing adoption line (their other labels stay), every other
    action as given."""
    labels = list(classification)
    text = description or ""
    if (_THIRD_READING_PASSED.match(text) or _RESOLUTION_ADOPTED.match(text)) and "passage" not in labels:
        labels.append("passage")
    if _HCR_ADOPTED_BOTH.match(text) and "concurrence" not in labels:
        labels.append("concurrence")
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


# ── Stored-text noise (rule C6; openstates/ddp_states/_stored_text.py) ─────────────────────────────────────────────────
# Whole lines of exact debris the PDF reader leaves in the STORED text (the offline proof on the Mac replica, 2026-12-17:
# scripts/stored_text_noise_proof.py). Vermont's PDF is its only text copy (the HTML is DoNotDownload). The page footer
# "Page 3 of 25" is a line of its own, 37,362 lines in 2,329 of 4,094 PDF documents, one total per document.
STORED_TEXT_NOISE = {
    "application/pdf": (StoredTextShape("page_footer", re.compile(r"Page \d{1,4} of \d{1,4}"), ("page", "of")),),
}


# ── Pre-diff cleaning (OPEN-1742) ─────────────────────────────────────────────────────────────────────────────────────
# The comparison text drops the same debris lines as the stored text (`STORED_TEXT_NOISE` above: one list, no second
# copy), on BOTH sides. A comparison made while the older version's stored text still has the "Page 3 of 25" lines and the
# newer one is already clean (the stored-text cleaner reached the archiver first) would show every footer as a removed
# line, and LegBot never rewrites a changelog once written; cleaned on both sides here, the result is the same whichever
# of the two texts has been refreshed. Indiana, Massachusetts and Virginia drop their footers in their own cleaners the
# same way. Whole lines only, unguarded as theirs are: nothing is stored from this text.


def _clean_vt_text(text: str, media_type: typing.Optional[str]) -> str:
    shapes = STORED_TEXT_NOISE.get(media_type or "", ())
    return clean_lines(text, shapes)[0] if shapes else text


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Vermont's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`, OPEN-1742)."""
    return _clean_vt_text(prior_text, prior_media_type), _clean_vt_text(raw_text, cur_media_type)
