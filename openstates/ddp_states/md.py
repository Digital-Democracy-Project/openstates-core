"""
Maryland's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

from openstates.ddp_states._text import HYPHEN_WRAP_SPACE, SENTENCE_BREAK


# ── Reader choice (replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ──────────────


def readers():
    """Maryland's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # OPEN-837: Maryland's chapter laws ("Chapters_noln/CH_<n>_<bill>.pdf", "noln" = no line numbers) are printed
    # without line numbers, and upstream's line-numbered reader keeps only numbered lines, so a chapter read to
    # nothing or to its cover line alone ("Ch. 560 / Chapter 560"). The bill texts (First, Third, Enrolled) number
    # every line. The shared reader decides from the document itself, not from the folder name: more than 10%
    # numbered lines -> the line-numbered reader, as before; otherwise the whole text. Measured 2026-11-24 on every
    # chapter PDF of 2026RS and 2026S1 (886), every Enrolled (238) and 306 First and 302 Third texts: a chapter
    # has at most 2% numbered lines and a bill text at least 29%, so every chapter reads whole and every bill text
    # reads exactly as before. The Racial Equity Impact Notes (69, no line numbers, at most 3%) read whole too.
    return {"application/pdf": extract_sometimes_numbered_pdf}


# ── Pre-diff text cleaning (OPEN-1239) ───────────────────────────────────────────────────────────────────────────────


# OPEN-1239: what Maryland's stored comparisons list as changed that is not a change. OPEN-1224 read all 2,379 stored
# comparisons (Mac replica, 2026-12-03, 466,136 changed lines): 45.0% are the same line with different spacing, 23.1%
# blank lines (all in the 886 chapter laws, which are printed indented with a blank line between lines), 6.1% the
# running "SENATE BILL n" / "HOUSE BILL n" line that moves from page to page, 4.9% "Annotated Code of Maryland" /
# "(2023 Replacement Volume and 2025 Supplement)" lines, and the chapter law's cover and page numbers; 1,095 of the
# 2,379 are 95% or more such lines. The rules, in this order:
#   1. whole lines that are not the bill's words are dropped: the running bill-number line ("HOUSE BILL 502" alone on a
#      line, in the middle of the text on a bill and between pages on a chapter), the page number ("–2–", "– 2 –"),
#      the chapter law's running head ("Ch. 374   2026 LAWS OF MARYLAND") and cover ("WES MOORE, Governor   Ch. 374",
#      then "Chapter 374" and "(House Bill 300)" in the first lines only) and its last line ("Approved by the
#      Governor, May 14, 2026."), and the two lines of the citation block, "Annotated Code of Maryland" and "(2023
#      Replacement Volume and 2025 Supplement)". The "BY repealing and reenacting ..." lines, "Article –" and
#      "Section" lines of that block are kept: which sections a bill amends is part of what it says.
#   2. the words are joined on single spaces, a space after a wrapped hyphen or slash is dropped (the shared rule from
#      Nebraska, `_text.py`), and so is one after a wrapped en dash ("three–" / "fifths"; Maryland prints its
#      hyphens as "–", and a spaced " – " title separator is left alone), and each sentence goes on its own line
#      (`SENTENCE_BREAK`, as Missouri's OPEN-1207), so a different indentation, line width or blank line is not a
#      changed line.
# The [square-bracket] deleted words and the CAPITAL-letter new words are text, not markers, and are left in (OPEN-1239
# does not decide how to show them).
_MD_RUNNING_HEADER = re.compile(r"^\s*(?:HOUSE|SENATE) BILL \d+\s*$")
_MD_PAGE_NUMBER = re.compile(r"^\s*[–-]\s*\d+\s*[–-]\s*$")
# OPEN-1310: a joint resolution's law is printed with the same running heads under "J.R. n" in place of "Ch. n" ("J.R. 2
# 2026 LAWS OF MARYLAND", "WES MOORE, Governor   J.R. 2") and a cover of "Joint Resolution n" and "(Senate Joint
# Resolution n)"; the lines were left in the middle of a sentence or table (SJ 2, 2026: "That after J.R. 2 2026 LAWS OF
# MARYLAND considering the recommendations ...", a salary table split by "WES MOORE, Governor J.R. 2"). Measured on all
# Maryland comparisons 2026-12-05: added lines with "LAWS OF MARYLAND" 6, "WES MOORE, Governor" 6 (the four joint
# resolutions SJ 1, SJ 2, HJ 5, HJ 6 and their kin), none anywhere else.
_MD_LAWS_HEAD = re.compile(r"^\s*(?:Ch\.|J\.R\.)\s*\d+\s+\d{4} LAWS OF MARYLAND\s*$")
_MD_GOVERNOR_LINE = re.compile(r"^\s*[A-Z][\w.' -]*,\s+Governor\s+(?:Ch\.|J\.R\.)\s*\d+\s*$")
_MD_COVER_LINE = re.compile(
    r"^\s*(?:Chapter\s+\d+|Joint Resolution\s+\d+|\((?:House|Senate)(?: Joint Resolution| Bill) \d+\))\s*$"
)
_MD_APPROVED = re.compile(r"^\s*Approved by the Governor,.*$")
_MD_CODE_CITATION = re.compile(
    r"^\s*(?:Annotated Code of Maryland|\(\d{4} Replacement Volume(?: and \d{4} [A-Za-z ]*Supplement)?\))\s*$"
)
_MD_NOISE_LINES = (_MD_RUNNING_HEADER, _MD_PAGE_NUMBER, _MD_LAWS_HEAD, _MD_GOVERNOR_LINE, _MD_APPROVED, _MD_CODE_CITATION)
# the cover is read only in the first lines of a text that starts with the Governor line
_MD_COVER_LINES = 5
_MD_EN_DASH_WRAP_SPACE = re.compile(r"(?<=[^\s–])– (?=\S)")


def _clean_md_text(text: str) -> str:
    """Maryland's comparison text: the running bill-number, page-number, chapter cover and Code-citation lines out,
    then the words, the space after a wrapped dash dropped, one sentence per line (OPEN-1239)."""
    lines = text.split("\n")
    has_cover = _MD_GOVERNOR_LINE.match(next((line for line in lines if line.strip()), "")) is not None
    kept = []
    seen = 0  # non-blank lines read so far
    for line in lines:
        if line.strip():
            seen += 1
        if any(rule.match(line) for rule in _MD_NOISE_LINES):
            continue
        if has_cover and seen <= _MD_COVER_LINES and _MD_COVER_LINE.match(line):
            continue
        kept.append(line)
    words = " ".join(" ".join(kept).split())
    words = HYPHEN_WRAP_SPACE.sub(lambda m: m.group(1) or m.group(0), words)
    words = _MD_EN_DASH_WRAP_SPACE.sub("–", words)
    return "\n".join(part for part in SENTENCE_BREAK.split(words) if part)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Maryland's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`, OPEN-1239). Exactly one
    underscored cleaner is called (the manifest's `quality.diff_cleaner: clean_md_text`, read by ddp-open-states'
    check-jurisdiction-drift.py); a later Maryland cleaner extends `_clean_md_text`, it does not add a second
    underscored call."""
    return _clean_md_text(prior_text), _clean_md_text(raw_text)
