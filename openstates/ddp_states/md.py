"""
Maryland's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import bisect
import difflib
import re
import typing

from openstates.ddp_states._text import HYPHEN_WRAP_SPACE, SENTENCE_BREAK


# ── Reader choice (replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ──────────────


def readers():
    """Maryland's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.common import extract_sometimes_numbered_pdf
    from openstates.fulltext.utils import pdfdata_to_text

    # OPEN-837: Maryland's chapter laws ("Chapters_noln/CH_<n>_<bill>.pdf", "noln" = no line numbers) are printed
    # without line numbers, and upstream's line-numbered reader keeps only numbered lines, so a chapter read to
    # nothing or to its cover line alone ("Ch. 560 / Chapter 560"). The bill texts (First, Third, Enrolled) number
    # every line. The shared reader decides from the document itself, not from the folder name: more than 10%
    # numbered lines -> the line-numbered reader, as before; otherwise the whole text. Measured 2026-11-24 on every
    # chapter PDF of 2026RS and 2026S1 (886), every Enrolled (238) and 306 First and 302 Third texts: a chapter
    # has at most 2% numbered lines and a bill text at least 29%, so every chapter reads whole and every bill text
    # reads exactly as before. The Racial Equity Impact Notes (69, no line numbers, at most 3%) read whole too.
    # OPEN-1308: a bill text's amended paragraph often begins on a line that has no line number (the paragraph
    # label "(2)" or "(C ) (1)" takes the numbered line and the first words of the paragraph sit on the line under
    # it, indented, with the number column empty). The shared reader keeps only numbered lines, so those first words
    # were lost from the stored Engrossed and Enrolled texts ("(2) REVIEW THE INFORMATION ..." for "(2) THE
    # LEGISLATIVE POLICY COMMITTEE SHALL HAVE 60 DAYS TO REVIEW THE INFORMATION ...") and every comparison against the
    # complete chapter law showed an invented change. Measured on the stored comparisons: at least 343 of 1,820.
    def extract_md_pdf(data, metadata):
        pdf_text = pdfdata_to_text(data)
        lines = pdf_text.split("\n")
        numbered = [line for line in lines if _MD_NUMBERED_LINE.match(line)]
        if len(numbered) / len(lines) <= _MD_NUMBERED_RATIO:  # same decision as the shared reader (10%)
            return extract_sometimes_numbered_pdf(data, metadata)
        return _md_numbered_text(lines)

    return {"application/pdf": extract_md_pdf}


# ── Numbered bill texts keep their unnumbered body lines (OPEN-1308) ────────────────────────────────────────────────

_MD_NUMBERED_LINE = re.compile(r"^\s*\d+\s+(.*)")
_MD_NUMBERED_RATIO = 0.10  # the shared reader's threshold: more numbered lines than this -> a line-numbered bill text
# An unnumbered line between the first and last numbered line is bill text unless it is one of the lines every bill
# prints there: the running bill-number head, the rules, the "EXPLANATION" legend (below), or a bare line number on a
# line of its own (a joint resolution's table prints them). OPEN-1308 first kept only lines indented 12 to 45 columns;
# OPEN-1315 took the bound out: real text sits outside it ("TECHNOLOGY” MEANS" at column 51 and a line at column 66 in
# HB 1532, a salary table's row labels at column 9 in SJ 2), while the cover, the signature block and the barcode are
# outside the numbered window or match the furniture list.
_MD_BARE_NUMBER = re.compile(r"^\s*\d+\s*$")
# A joint resolution's running head prints the page number on the left, so the numbered-line pattern takes it as a line
# number and its words ("SENATE JOINT RESOLUTION 2") would stay in the middle of the text: dropped here, only this exact shape.
_MD_JR_HEAD = re.compile(r"^(?:HOUSE|SENATE) JOINT RESOLUTION \d+\s*$")
_MD_UNNUMBERED_FURNITURE = re.compile(
    r"^\s*(?:(?:HOUSE|SENATE) (?:BILL|JOINT RESOLUTION) \d+\b.*|_{5,}.*|EXPLANATION:.*|Underlining indicates.*|Strike out indicates.*"
    r"|\[Brackets\] indicate.*|amendment\.|Italics indicate.*|\*[a-z]{2}\d+\*|CHAPTER\s*_+.*|ENROLLED BILL|EMERGENCY BILL"
    r"|Proofreader\.|President\.|Speaker.*|Governor\.|Approved:.*)\s*$"
)


def _md_numbered_text(lines: typing.List[str]) -> str:
    """A line-numbered Maryland bill text: each numbered line's words, and between the first numbered line and the
    last the unnumbered lines that carry bill text (OPEN-1308), in the order the PDF prints them."""
    first = next(i for i, line in enumerate(lines) if _MD_NUMBERED_LINE.match(line))
    last = max(i for i, line in enumerate(lines) if _MD_NUMBERED_LINE.match(line))
    kept = []
    for i, line in enumerate(lines):
        match = _MD_NUMBERED_LINE.match(line)
        if match:
            if not _MD_JR_HEAD.match(match.group(1)):
                kept.append(match.group(1))
        elif first < i < last and line.strip() and not _MD_BARE_NUMBER.match(line) and not _MD_UNNUMBERED_FURNITURE.match(line):
            kept.append(line.strip())
    return "\n".join(kept)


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

# OPEN-1309: spacing the printed texts do not agree on, after the OPEN-1239 rules. OPEN-1308's reading of all Maryland
# comparisons (Mac replica, 2026-12-05): 5,730 of 57,422 changed lines (10.0%, 850 of the 1,820 comparisons) equal a line
# on the other side once the spaces are taken out. By what sits next to the missing or extra space: 74% a paragraph
# label and the word after it ("(1)Subject" / "(1) Subject", "(B)“APPLICABLE"), 6% a quotation mark or bracket next to
# a word, 3% two labels ("(3)(I)" / "(3) (I)"), a space before a comma, semicolon or closing bracket or inside a label
# ("country , OR", "(H )", "( F)"). Each rule below only adds or drops spaces, never a character, so no word is hidden.
# Not covered: two words run together inside the PDF ("GENERALLYASSISTING"), 6% of these lines: a rule cannot know
# where the space belongs.
_MD_LABEL = re.compile(r"(?<!\w)\(\s*([A-Za-z]{1,4}|\d{1,3})\s*\)\s*(?=[^\s.,;:)\]])")
_MD_NUMBER_LABEL = re.compile(r"(?<!\w)(\d{1,3})\.(?=[A-Z])")
_MD_SPACE_BEFORE_PUNCT = re.compile(r"(?<=[\w)”])\s+(?=[,;\]])")
_MD_SPACE_BEFORE_LEADER = re.compile(r"(?<=\))\s+(?=\.{3,})")
_MD_SPACE_BEFORE_BRACKET = re.compile(r"(?<=[\w,;”])(?=\[)")
_MD_SPACE_AFTER_CLOSER = re.compile(r"(?<=[\]”])(?=[A-Za-z“])")


def _md_spacing(words: str) -> str:
    words = _MD_LABEL.sub(lambda m: f"({m.group(1)}) ", words)
    words = _MD_NUMBER_LABEL.sub(lambda m: f"{m.group(1)}. ", words)
    words = _MD_SPACE_BEFORE_PUNCT.sub("", words)
    words = _MD_SPACE_BEFORE_LEADER.sub("", words)
    words = _MD_SPACE_BEFORE_BRACKET.sub(" ", words)
    return _MD_SPACE_AFTER_CLOSER.sub(" ", words)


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
    words = _md_spacing(words)
    return "\n".join(part for part in SENTENCE_BREAK.split(words) if part)


# OPEN-1358: what the printed texts still disagree on after the rules above, found on HB 1532 (2026), Enrolled to Chapter
# 353: 18 changed lines (9.0k characters), every one the same words. Two shapes. (a) Two words run together in one
# printing ("DISTRICTENERGY", "DUPLICATIVEINTERCONNECTION", "ON-SITEBACKUP"), or a label stuck to the next word ("AND
# C.THE STATUS" where the other text has "AND C." / "THE STATUS" on two lines): the same letters, different spaces
# (OPEN-1309 left these: a rule cannot know where the space belongs, but a comparison can, because the other text has
# the words). (b) A paragraph label printed in another place in the line ("(ii) For construction related to an existing
# [overhead] transmission line" / "For construction related to an existing [overhead] transmission (ii) line", "B.AN
# ANALYSIS" / "AN B.ANALYSIS"). The rule, as OPEN-1311 does for Mississippi (the same block walk): a changed block whose
# removed and added lines carry the same letters in the same order, with the spaces and the paragraph labels taken out,
# AND the same paragraph labels in the same order (so a label that was renumbered, or two labels that swapped, stays a change), is not a change; the
# prior text's lines for it are made equal to the new text's. A block with any other letter, a word moved, added or dropped,
# or a label that is not on both sides stays exactly as it was; no letter is ever added or dropped, and the stored text is
# never changed. Several lines can pair with one or several on the other side (up to _MD_PAIR_LINES each).
_MD_PAIR_LINES = 4
_MD_PARAGRAPH_LABEL = re.compile(
    r"\(\s*(?:[A-Za-z]{1,4}|\d{1,3})\s*\)|(?<![A-Za-z0-9])(?:[A-Za-z]|\d{1,3})\.(?!\d)"
)


def _md_pair_key(lines: typing.Sequence[str]) -> typing.Tuple[str, typing.Tuple[str, ...]]:
    """The letters of the lines with the spaces and the paragraph labels out, and the labels themselves."""
    joined = " ".join(lines)
    labels = ["".join(label.split()) for label in _MD_PARAGRAPH_LABEL.findall(joined)]
    return "".join(_MD_PARAGRAPH_LABEL.sub("", joined).split()), tuple(labels)


def _md_pair_block(prior_lines: typing.List[str], raw_lines: typing.List[str]) -> typing.List[str]:
    """`prior_lines` with every run of lines that has the same key as a run of `raw_lines` (in the same order) replaced
    by that run."""
    index: typing.Dict[typing.Tuple[str, typing.Tuple[str, ...]], typing.List[typing.Tuple[int, int]]] = {}
    for j in range(len(raw_lines)):
        for m in range(1, _MD_PAIR_LINES + 1):
            if j + m <= len(raw_lines):
                key = _md_pair_key(raw_lines[j : j + m])
                if key[0]:
                    index.setdefault(key, []).append((j, m))
    out: typing.List[str] = []
    p = q = 0
    while p < len(prior_lines):
        hit = None
        for n in range(1, _MD_PAIR_LINES + 1):
            key = _md_pair_key(prior_lines[p : p + n])
            starts = index.get(key) if p + n <= len(prior_lines) else None
            if starts:
                at = bisect.bisect_left(starts, (q, 0))
                if at < len(starts):
                    hit = (n, starts[at])
                    break
        if hit is None:
            out.append(prior_lines[p])
            p += 1
        else:
            n, (j, m) = hit
            out.extend(raw_lines[j : j + m])
            p += n
            q = j + m
    return out


def match_md_spacing_and_moved_labels(prior: str, raw: str) -> str:
    """`prior` with every changed block that only differs in spacing or in where a paragraph label sits made equal to
    `raw`'s lines (OPEN-1358). Not underscored on purpose: `clean_text` must call exactly one underscored cleaner."""
    prior_lines, raw_lines = prior.split("\n"), raw.split("\n")
    out: typing.List[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, prior_lines, raw_lines, autojunk=False).get_opcodes():
        if tag == "replace":
            out.extend(_md_pair_block(prior_lines[i1:i2], raw_lines[j1:j2]))
        else:
            out.extend(prior_lines[i1:i2])
    return "\n".join(out)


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
    underscored call. After both sides are cleaned, a changed block that only differs in spacing or in where a paragraph
    label sits is made equal on both sides (OPEN-1358)."""
    prior, raw = _clean_md_text(prior_text), _clean_md_text(raw_text)
    return match_md_spacing_and_moved_labels(prior, raw), raw
