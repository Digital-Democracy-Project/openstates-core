"""
New Mexico's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536; OPEN-554 moved them here
unchanged from the generic code that used to hold them).
"""

import re
import typing

from openstates.ddp_states.az import _reflow_paragraphs


# ── Pre-diff text cleaning (OPEN-1106) ───────────────────────────────────────────────────────────────────────────────


# OPEN-1106: New Mexico had no cleaner. Read on every stored comparison (Mac replica, 2026-11-30: 213 non-empty
# comparisons, 175 bills, 86,029 changed lines), most of the changed lines were not changes: the same words wrapped
# at different widths and padded with different runs of spaces. The 127 "Final Version" comparisons (nmlegis.gov's
# typeset final PDF against the last substitute or the introduced text) carry the most: the final PDF has no header
# block, wraps at its own width, and prints a running bill tag at the end of some lines ("...a particularly          SM
# 21", "...fund.   HAFC/HB 4/a"). 33 of the 213 comparisons were 95% or more such lines.
#
# What the cleaner does, on local copies for the comparison only (the stored text is never touched, as in every
# state's cleaner):
#   * drops the header block, which only the substitutes and the introduced text print: the bill line ("HOUSE BILL
#     4", "SENATE MEMORIAL 21"), the session line ("57TH LEGISLATURE - STATE OF NEW MEXICO - SECOND SESSION, 2026"),
#     "INTRODUCED BY" with the sponsor lines after it (and the "FOR THE ... COMMITTEE" line some print there), up to
#     the title line ("AN ACT", "A MEMORIAL", "A JOINT RESOLUTION", ...);
#   * drops each "- 3 -" page line and each Legislative Counsel tracking line (".233818.1", a different number on
#     every substitute);
#   * cuts the running bill tag off the end of a line (two or more spaces, then "SB 73", "SM 21", "HAFC/HB 4/a");
#   * then Arizona's reflow (`_reflow_paragraphs`: runs of spaces to one, one sentence per line), so a different
#     wrap width or spacing is not a difference.
# Left as printed: "[bracketed]" deleted-language markers, "[NEW MATERIAL]", and every other word.
_NM_HEADER_LINE_RES = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?:HOUSE|SENATE)(?: [A-Z]+)* (?:BILL|MEMORIAL|RESOLUTION) \d+[A-Z]*(?:/[A-Za-z]+)*",
        r"\d+(?:ST|ND|RD|TH) LEGISLATURE - STATE OF NEW MEXICO\b.*",
        r"- \d+ -",
        r"\.\d+\.\d+",
    )
)
_NM_INTRODUCED_BY = re.compile(r"INTRODUCED BY\b.*")
# The line that ends the sponsor lines: the bill's type ("AN ACT", "A MEMORIAL", "A JOINT RESOLUTION", "A JOINT
# MEMORIAL", "A RESOLUTION"). Read on all 1,113 stored New Mexico documents (Mac replica, 2026-11-30): 816 print
# "INTRODUCED BY", and the title line is 2 to 5 lines below it in 811 of them (571 at 2, 218 at 3, 20 at 4, 2 at 5).
# The other five are not bills' texts as printed here: 3 "Amendments in Context" papers (not versions, OPEN-637) and
# the two General Appropriation Acts (HB 133, SB 228), which print no "AN ACT" line at all, so a search with no limit
# would take the whole bill for a sponsor list. Without a title line within the next eight lines (the limit leaves
# room above the longest of 5), only the "INTRODUCED BY" line is dropped and the sponsor names stay in the comparison.
_NM_TITLE_LINE = re.compile(r"AN ACT|A (?:JOINT )?(?:MEMORIAL|RESOLUTION)")
_NM_TAG_AT_END = re.compile(r"\s{2,}(?:[A-Z]+/)?[A-Z]{1,4} ?\d+[A-Z]?(?:/[A-Za-z]+)*$")


def _clean_nm_text(text: str) -> str:
    """New Mexico-only cleaner, see the block comment above: header, page and tracking lines dropped, the running bill
    tag cut off, then the text reflowed to one sentence per line."""
    lines = [line.strip() for line in text.split("\n")]
    kept = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if _NM_INTRODUCED_BY.fullmatch(line):
            end = next((j for j in range(i + 1, min(i + 9, len(lines))) if _NM_TITLE_LINE.fullmatch(lines[j])), i)
            i = end if end > i else i + 1
            continue
        i += 1
        if not line or any(p.fullmatch(line) for p in _NM_HEADER_LINE_RES):
            continue
        kept.append(_NM_TAG_AT_END.sub("", line))
    return _reflow_paragraphs("\n".join(kept))


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """New Mexico's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_nm_text(prior_text), _clean_nm_text(raw_text)


# ── Version rules (moved unchanged from openstates/utils/version_ordering.py, OPEN-554) ─────────────────────────────


# OPEN-637: New Mexico's "Amendments in Context" is the legislature's marked-up working copy
# (the bill with adopted amendments marked in place), not a version of the bill; Ramon,
# 2026-11-19: keep it as a document, out of the version list (option A, no OCR). Most of these
# PDFs are "Microsoft: Print To PDF" files whose text is drawn as shapes, so they extract to the
# page header only ("57TH LEGISLATURE - STATE OF NEW MEXICO - SECOND SESSION, 2026"). Mac
# replica, 2026 regular session (2026-11-18): n=85 min=64 median=72 max=183,360, 79 under 200
# characters, all 85 with a stored comparison. In the dev LegBot sample (OPEN-618) every
# changelog into one said the bill was emptied, and 9 summaries failed because one was the
# newest text. The official texts stay versions: "introduced version", the committee
# substitutes ("JC substitute", ...) and "Final Version" (OPEN-635).
PROCEDURAL_DOCUMENT_NOTES = frozenset({"Amendments in Context"})


# ── A "PP substitute" ranks below the committee's own substitute (OPEN-1813) ─────────────────────────────────────────
# nmlegis.gov's "PP" paper is the "Proposed Committee Substitute", a discussion draft posted before the committee acts
# (read on the site 2026-12-23, OPEN-1811: SB 283, SB 261, SB 274, HB 371). The committee's own substitute (CT, JU, RU, FC,
# AF: STBTC, SJC, SRC, SFC, HAFC), dated later, supersedes it. Both note shapes ("PP substitute", "CT substitute") are stage
# 1 with ordinal 0.0 and no date, so they tied and "latest" followed row order (Mac replica, 2026-12-23: 4 bills). The PP
# paper keeps its stage and moves to ordinal -0.5: below every other substitute of the stage (all 0.0), and the stage part of
# the key still places it above "introduced version".
_PP_SUBSTITUTE_RE = re.compile(r"\bPP substitute\b", re.IGNORECASE)


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """New Mexico's (stage, ordinal) for `version_ordering.version_sort_key` for a "PP substitute", or None to keep
    `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    if _PP_SUBSTITUTE_RE.search(note):
        return (STAGE_AMENDMENT, -0.5)
    return None


# ── A paper with no readable text is not a bill version (OPEN-1815) ──────────────────────────────────────────────────
# nmlegis.gov's "SFC Amendment for HB2" (`HB0002FCS.pdf`) is the Senate Finance Committee's "DO PASS, amended as follows"
# report, a 285-page scan with no text layer. The note reads "FC substitute" (it comes from the file-name suffix) and the
# archive stored 285 form feeds (one per page, `is_error` true) as a bill version, so HB 2 showed two substitutes where the
# site has one (HAFC's, 2/03). Read on the Mac replica (2026-12-23, select only): of 1,113 stored New Mexico documents,
# exactly 1 has no text but whitespace (this one; it is also the only `is_error` row), and it is 1 of the 9 "FC substitute"
# papers (the other 8 hold 868 to 309,497 characters of real text). `is_amendment_text` (core's hook for a paper whose text
# says what it is) reads this per-state pattern; a document with no text at all (None or "") is never excluded, only one
# whose text is whitespace alone. Applies to New Mexico only; it changes `is_bill_version`, not any sort key.
AMENDMENT_TEXT_OPENING = re.compile(r"\A\s*\Z")
