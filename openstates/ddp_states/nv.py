"""
Nevada's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536; OPEN-554 moved them here
unchanged from the generic code that used to hold them).
"""

import re
import typing


# ── Pre-diff text cleaning (OPEN-970) ───────────────────────────────────────────────────────────────────────────────


# OPEN-970: Nevada's "As Enrolled" text is the printed enrolled PDF, while "As Introduced" and "Reprint <N>" are the
# bill's body only, so every Enrolled comparison was mostly noise (the Nevada full-pipeline sample, 25 bills, 45 stored
# comparisons, 23 of them ending at "As Enrolled": SB 7's "removes two rules" and SB 6's eight "Sections Modified"
# were both inventions of this noise). Three shapes, all read on those texts:
#   the front matter: an Enrolled text opens with a title page ("Senate Bill No. 7-Senator Cannizzaro", "CHAPTER....."
#   or "FILE NUMBER.....", the title "AN ACT relating to ..."), the "Legislative Counsel's Digest:", the "EXPLANATION -
#   Matter in bolded italics is new ..." line and, for a bill, "THE PEOPLE OF THE STATE OF NEVADA, REPRESENTED IN /
#   SENATE AND ASSEMBLY, DO ENACT AS FOLLOWS:". Introduced and Reprint texts hold the same digest, with no heading, at
#   the top, so the digest goes from both kinds: an Enrolled text from its title page to the enacting clause (or, for a
#   resolution, to its first "RESOLVED" or "WHEREAS" line); any other text from its first line to its first
#   "Section 1." / "Sec. 1." / "RESOLVED" / "WHEREAS" line, unless its first line is itself one of those or a numbered
#   section (a bill with no digest starts at "Section 1." and is not cut) or that prefix never says "this bill" (or
#   "this joint resolution"), which every digest in the sample does, so other pre-section text is kept;
#   the page footers of the printed pages: the session line ("-  36th Special Session (2025)"), the page number
#   ("-2-") and the end mark ("20   ~~~~~   25");
#   indentation: every line is cut to its words and joined by one space (the printed text indents every section and
#   subsection, the body-only texts do not), and blank lines go.
# Every other line is kept with its words. A text whose front matter has no enacting clause and no "RESOLVED" or
# "WHEREAS" line keeps it (nothing is guessed). The page footer shapes are the ones in the 36th Special Session; a
# regular session's footer ("83rd Session (2025)") is matched by the same shape but was not seen.
_NV_TITLE_PAGE_RE = re.compile(
    r"\s*(?:Senate|Assembly)(?: Joint| Concurrent)? (?:Bill|Resolution) No\. [1-9]\d*\s*[–-]"
)
_NV_ENACTING_CLAUSE_RE = re.compile(r"\s*SENATE AND ASSEMBLY, DO ENACT AS FOLLOWS:\s*")
_NV_PREAMBLE_RE = re.compile(r"\s*(?:RESOLVED|WHEREAS)\b")
_NV_BODY_START_RE = re.compile(r"\s*(?:(?:Section|Sec\.) 1\.\s|RESOLVED\b|WHEREAS\b)")
_NV_NUMBERED_SECTION_RE = re.compile(r"\s*(?:Section|Sec\.) [1-9]\d*(?:\.\d+)?\.\s")
_NV_DIGEST_RE = re.compile(r"\bthis (?:bill|(?:joint |concurrent )?resolution)\b", re.IGNORECASE)
_NV_FOOTER_RES = (
    re.compile(r"\s*[–-]?\s*[1-9]\d*(?:st|nd|rd|th)(?: Special)? Session \(\d{4}\)\s*[–-]?\s*"),
    re.compile(r"\s*[–-]\s*[1-9]\d*\s*[–-]\s*"),
    re.compile(r"\s*\d+\s+~{3,}\s+\d+\s*"),
)


def _drop_nv_front_matter(lines: typing.List[str]) -> typing.List[str]:
    """The lines without the title page and the digest (see the block comment above)."""
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None:
        return lines
    if _NV_TITLE_PAGE_RE.match(lines[first]):
        for i in range(first + 1, len(lines)):
            if _NV_ENACTING_CLAUSE_RE.fullmatch(lines[i]):
                return lines[i + 1 :]
            if _NV_PREAMBLE_RE.match(lines[i]):
                return lines[i:]
        return lines
    if _NV_BODY_START_RE.match(lines[first]) or _NV_NUMBERED_SECTION_RE.match(lines[first]):
        return lines
    for i in range(first + 1, len(lines)):
        if _NV_BODY_START_RE.match(lines[i]):
            # only a prefix that talks about "this bill" is a digest (all 34 such prefixes in the sample do)
            # (OPEN-1776: so is a prefix that opens with the kept SUMMARY / FISCAL NOTE cover block, digest or not)
            if _NV_DIGEST_RE.search(" ".join(lines[:i])) or _NV_SUMMARY_RE.match(lines[first]):
                return lines[i:]
            return lines
    return lines


def _clean_nv_text(text: str) -> str:
    """Nevada-only cleaner, see the block comment above: the title page, the digest, the explanation and enacting
    lines, the page footers, indentation and blank lines are dropped; every other line is kept with its words."""
    kept = []
    for line in _drop_nv_front_matter(text.split("\n")):
        if line.strip() and not any(footer.fullmatch(line) for footer in _NV_FOOTER_RES):
            kept.append(" ".join(line.split()))
    return "\n".join(kept)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Nevada's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_nv_text(prior_text), _clean_nv_text(raw_text)


# ── Version rules ─────────────────────────────────────────────────────────────────────────────────────────────────────


# OPEN-849: Nevada's amendment papers are not versions of the bill. The scraper listed each "Amendment <N>" (the
# site's Bills/Amendments/A_<bill>[_R<N>]_<N>.pdf: the proposed amendment to the introduced text or to a reprint) as a
# version beside the real texts ("As Introduced", "Reprint <N>", "As Enrolled"). On the Mac replica (2026-11-24) the
# 26 such rows were stored as versions with a comparison each, and 10 "As Enrolled" texts were compared against one.
# OPEN-830 (openstates-scrapers #269) makes the scraper list them as documents; this keeps the rows already stored,
# and any re-listed one, out of the lineage, as Missouri's and Alabama's amendment papers are. Their stage (an amendment,
# note_stage) is unchanged, so they do not count as versions with no stage. "Reprint <N>", the bill reprinted with
# an adopted amendment, is a real version (note_stage, OPEN-849).
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(r"\Aamendment [1-9]\d*\Z", re.IGNORECASE)


# ── Cover block kept (OPEN-1776) ─────────────────────────────────────────────────────────────────────────────────────


# OPEN-1776: Nevada's bills print a cover block above the Legislative Counsel's Digest: "SUMMARY—<one sentence>. (BDR
# 43-26)" and "FISCAL NOTE: Effect on Local Government: ... Effect on the State: ...", sometimes with a "CONTAINS
# UNFUNDED MANDATE" line. It has no printed line numbers, so upstream's line-numbered reader (which keeps only
# numbered lines) dropped it: 0 of 248 stored "As Introduced" texts held the word SUMMARY, though all 248 PDFs (and all
# 22 "Reprint <N>" PDFs) print it. The block runs from the "SUMMARY" line to the "EXPLANATION - Matter in bolded
# italics ..." line or the "~" mark line, whichever comes first (in all 270 such PDFs one of them follows), or to the
# first numbered line when neither does. Only a block printed above the first numbered line is kept, and only for a
# numbered PDF: the texts the simple reader handles (the printed "As Enrolled" ones) already hold it.
_NV_SUMMARY_RE = re.compile(r"\s*SUMMARY\s*—")
_NV_COVER_END_RE = re.compile(r"\s*(?:EXPLANATION\b|~+\s*$)")
_NV_NUMBERED_LINE_RE = re.compile(r"\s*\d+\s+(.*)")


def _text_after_line_numbers_keeping_cover_block(pdf_text: str) -> str:
    """Upstream's `text_after_line_numbers`, with the cover block (SUMMARY and FISCAL NOTE lines) kept in front."""
    from openstates.fulltext.utils import text_after_line_numbers

    lines = pdf_text.split("\n")
    first_numbered = next((i for i, line in enumerate(lines) if _NV_NUMBERED_LINE_RE.match(line)), len(lines))
    start = next((i for i in range(first_numbered) if _NV_SUMMARY_RE.match(lines[i])), None)
    body = text_after_line_numbers(pdf_text)
    if start is None:
        return body
    end = next(
        (i for i in range(start, first_numbered) if _NV_COVER_END_RE.match(lines[i])),
        first_numbered,
    )
    cover = [" ".join(line.split()) for line in lines[start:end] if line.strip()]
    return "\n".join(cover + [body])


def read_nevada_pdf(data: bytes, metadata: typing.Any) -> str:
    """Upstream's `extract_sometimes_numbered_pdf`, reading a numbered bill with its cover block kept."""
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    return extract_sometimes_numbered_pdf(
        data, metadata, numbered_reader=_text_after_line_numbers_keeping_cover_block
    )


# ── Reader choice (moved unchanged from openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS, OPEN-554) ────────────


def readers():
    """Nevada's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.al import read_without_struck_text
    # OPEN-591: struck-out words removed by Alabama's reader, see fulltext/al.py.
    return {"application/pdf": read_without_struck_text(read_nevada_pdf)}
