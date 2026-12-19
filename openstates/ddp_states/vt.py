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


# OPEN-1633 (Ramon, 2026-12-13, "Give them Passed both"): the 14 House simple resolutions (HR 1-12, 16, 17; the "27
# 'Read and adopted'" of OPEN-1624 are these and SCR 1-13) are adopted by the House alone, by one line each: "Read and
# adopted" (7) or "Adopted" (7), stored under the House and tagged `passage` by OPEN-1624, which the stage rule reads
# as Passed one chamber (origin chamber). Ramon's call is that they read Passed both chambers, as the SCRs (13, House
# concurrence) and the HCRs already do. These two texts are not enough to tell an HR from a joint resolution: the 5
# House joint resolutions (JRH 3, 5, 6, 10, 12) are also adopted by the House with the bare line "Adopted", then by
# the Senate, and they must keep the stages they read (Passed one chamber at the House's line, Passed both at the
# Senate's message), so this reads the bill's identifier ("HR <n>", never "HCR", "SR", "JRH"), which only
# `classify_bill_action` (OPEN-1244) is given. The label added is `concurrence` (the stage rule reads it as Passed
# both chambers whatever the chamber), on top of the `passage` the line keeps (core's latest passage date and the
# labels OPEN-1624 set stay). An HR has no second adoption line, so this one line makes the only entry: Passed both
# chambers with no Passed one chamber before it (14 more bills in the stage check's `passed_both_without_passed_one`);
# that is the cost of the decision. HR 13-15 and 18 have no adoption and stay Introduced. Resolutions never count on
# the scorecard (the counted votes are roll calls on bills): no vote label is touched here.
_HR_IDENTIFIER = re.compile(r"^\s*HR\s+\d+\s*$", re.IGNORECASE)
_HR_ADOPTED = re.compile(r"^\s*(?:Read and adopted|Adopted)\s*$", re.IGNORECASE)


def classify_bill_action(
    *,
    identifier: typing.Optional[str],
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels given its bill: a House simple resolution's (HR) adoption line takes `concurrence` as well as
    the `passage` it already has, so the stage rule reads Passed both chambers. Every other action keeps its labels."""
    labels = list(classification)
    if (
        _HR_IDENTIFIER.match(identifier or "")
        and _HR_ADOPTED.match(description or "")
        and "passage" in labels
        and "concurrence" not in labels
    ):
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
