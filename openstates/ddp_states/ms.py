"""
Mississippi's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import difflib
import re
import typing


# ── Pre-diff text cleaning ──────────────────────────────────────────────────────────────────────────────────────────


# OPEN-949: Mississippi's comparisons were mostly noise. Measured on the Mac replica (every stored comparison, 3,602 of
# them, 1,801 HTML and 1,801 PDF, 2026-11-27): the HTML text opens with a header block ("MISSISSIPPI LEGISLATURE",
# the session, the committee, the author, the bill number, the stage in parentheses) whose stage line and bill number
# line change with every version, so "(As Passed the Senate)" appearing after the bill number was a changed line of
# its own; 850 of the 1,801 HTML comparisons changed nothing else. Three shapes, each only as a whole line, as printed
# (no padded or indented one was seen):
#   the stage line, one of "(As Passed the House)", "(As Passed the Senate)", "(As Sent to Governor)", "(As Adopted
#   by House)", "(As Adopted by Senate)", "(As Adopted by House and Senate)", "(As Adopted by Senate and House)" and
#   "(COMMITTEE SUBSTITUTE)" (all 1,795 occurrences sit in lines 10 to 19 of an HTML document);
#   the bill number line, "House Bill 1606", "Senate Concurrent Resolution 5" (the chamber, "Concurrent" for a
#   concurrent resolution, "Bill" or "Resolution", the number; 1,795 in HTML, none in PDF), no "No." and nothing else on
#   the line, so a sentence that cites a bill ("... established in House Bill No. 1, 2026") is body text and stays;
#   the "* * *" mark that stands for text left out between two sections (385 in the PDFs, none in the HTML), which
#   moves from one version to the next.
# Blank lines go as well: 31,962 of the short changed lines were empty, and a blank line added or removed is not a word.
# OPEN-1262: a run of spaces inside a line is one space. The PDF text pads a line differently from one version to the
# next ("SECTION 1.      As used" against "SECTION 1.     As used"), and that padding alone made a changed line: 25.9% of
# all changed lines in the 619 stored non-empty comparisons (Mac replica, 2026-12-03) were spacing-only, 18 comparisons
# were nothing else (HR 12's only change is one padded line), and LegBot was asked to describe them. Only a run of two or
# more spaces BETWEEN two non-space characters is collapsed; the leading and trailing spaces of a line, tabs and every
# word stay as printed. Re-wrapped lines (the same words with the line break moved) are a separate question, left open
# by OPEN-949 and parked with the word-level diff (OPEN-282, OPEN-967, OPEN-971).
# Every other line is left as it was. A bare year or number line ("1985.", "5") is body text (the tail of a
# wrapped sentence, a table cell) and stays; so do the budget lines ("........ $") and the list markers.
_MS_HEADER_LINE_RE = re.compile(
    r"\((?:As Passed the (?:House|Senate)|As Sent to Governor"
    r"|As Adopted by (?:House|Senate)(?: and (?:House|Senate))?|COMMITTEE SUBSTITUTE)\)"
    r"|(?:House|Senate)(?: Concurrent)? (?:Bill|Resolution) [1-9]\d*"
    r"|\* \* \*"
)


_MS_INNER_SPACES_RE = re.compile(r"(?<=\S) {2,}(?=\S)")


# OPEN-1263 (Ramon, 2026-12-05: the comparison should stop showing capital-letters-only differences): the legislature
# re-types a heading or a defined term between versions ("SECTION 1." against "Section 1.", "Twenty Thousand Dollars"
# against "twenty thousand dollars", "Department" against "department"). Measured on the Mac replica over all 1,801 stored
# PDF comparisons (LegBot's stream, 2026-12-05): 150 lines in 34 comparisons differ from a line of the other version only
# by case, 204 of the 134,941 changed lines (0.15%); none of the 1,801 comparisons is only that. Only a LINE that is not in
# the prior version as printed but is one apart from its capital letters is made the prior's line, so the diff does not
# show it; every line with another word, a different spacing (already collapsed) or no counterpart stays, and the stored
# text is never changed. A character-by-character check of all 150 rewritten lines found each one the same length as its
# counterpart and differing only in the case of letters (no accent, spelling or other character), all plain ASCII.
def _case_key(line: str) -> str:
    """The line in lower case, for comparing lines that may differ only by capital letters. `casefold()` is not used: it
    also equates different spellings ("Straße" and "STRASSE", a ligature and its letters); a line whose lower-case form
    has another length is its own key, so it can only match itself."""
    lowered = line.lower()
    return lowered if len(lowered) == len(line) else line


def _match_case_only_lines(prior: str, raw: str) -> str:
    """`raw` with every line that differs from a line of `prior` only by capital letters replaced by that prior line."""
    prior_lines = prior.split("\n")
    exact = set(prior_lines)
    by_case: typing.Dict[str, str] = {}
    for line in prior_lines:
        by_case.setdefault(_case_key(line), line)
    return "\n".join(
        line if line in exact else by_case.get(_case_key(line), line)
        for line in raw.split("\n")
    )


# OPEN-1311 (Ramon, 2026-12-05: the comparison should stop showing re-wrapped lines): the PDF text is hard-wrapped, and a
# word added or dropped early in a paragraph moves the line breaks after it, so a paragraph whose words did not change at
# all can come out as removed and added lines ("... in force from and / after July 1" against "... in force from / and
# after July 1"). Only a changed BLOCK whose removed lines and added lines carry exactly the same words in the same order is
# treated as a re-wrap (made equal to the prior's lines); a block with any other word, a word moved, a hyphenated word
# broken at the line end, or a real edit anywhere in it stays exactly as it was, and the lines are not re-flowed (core's
# Arizona and Michigan reflow notes say a blanket reflow coarsens the diff and can make it worse). Measured on the Mac
# replica over all 1,801 stored PDF comparisons (LegBot's stream, 2026-12-05): 43 blocks in 38 comparisons are pure
# re-wraps, 353 of the 134,941 changed lines (0.26%); none of the comparisons is only that. The stored text is never changed.
def _match_rewrapped_blocks(prior: str, raw: str) -> str:
    """`raw` with every changed block that only re-wraps the same words replaced by the prior text's lines for it."""
    prior_lines, raw_lines = prior.split("\n"), raw.split("\n")
    out: typing.List[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, prior_lines, raw_lines, autojunk=False
    ).get_opcodes():
        if (
            tag == "replace"
            and " ".join(prior_lines[i1:i2]).split()
            == " ".join(raw_lines[j1:j2]).split()
        ):
            out.extend(prior_lines[i1:i2])
        else:
            out.extend(raw_lines[j1:j2])
    return "\n".join(out)


def _clean_ms_text(text: str) -> str:
    """Mississippi-only cleaner, see the block comment above: blank lines and the whole-line stage, bill number and
    "* * *" lines are dropped, a run of spaces between two characters becomes one space (OPEN-1262), every other
    line is kept as it was."""
    return "\n".join(
        _MS_INNER_SPACES_RE.sub(" ", line)
        for line in text.split("\n")
        if line.strip() and not _MS_HEADER_LINE_RE.fullmatch(line)
    )


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Mississippi's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`). Each side is cleaned (blank
    lines, stage lines, spacing, OPEN-1262); then a line of the new text that only changed its capital letters is matched to
    the prior text's (OPEN-1263), and then a changed block that only re-wraps the prior text's words (OPEN-1311)."""
    prior = _clean_ms_text(prior_text)
    return prior, _match_rewrapped_blocks(
        prior, _match_case_only_lines(prior, _clean_ms_text(raw_text))
    )


# ── Version rules (OPEN-807) ─────────────────────────────────────────────────────────────────────────────────────────


# OPEN-807: the bill's history XML on billstatus.ls.state.ms.us (<session>/pdf/history/<HB|SB..>/<bill>.xml) lists,
# beside the bill's texts, the amendments adopted along the way under <AMENDMENTS>, and the scraper stores the adopted
# ones and the amendment reports as versions (scrapers/ms/bills.py, "# amendments"). These are motions, not versions
# of the bill (read on the site's pages and the stored names, Mac replica, 2026 and 20261E sessions, 2026-11-23):
#   "Amendment No <N>", "Committee Amendment No <N>", "Amendment No <N> (Cmte Sub)" (an amendment to the committee
#   substitute), "Amendment No <N> to [Committee ]Amendment No <M>", "Substitute No <N> for Committee Amendment No
#   <M>", each followed by its disposition and vote in parentheses ("(Adopted) (Voice Vote)"; "({Vote})" as printed):
#   one HAM / SAM entry, the amendment paper itself ("AMENDMENT NO 1 PROPOSED TO House Bill No. 1 BY: Representative
#   ... AMEND on lines 44 & 45 ..."; HB 1924's "COMMITTEE AMENDMENT NO 1 PROPOSED TO House Bill No. 1924 BY:
#   Committee Amend by striking all after the enacting clause ..."), 464 of the 6,542 versions.
#   "Amendment Report for <House|Senate> <Bill|Concurrent Resolution> No. <N>": the AMRPT entry, one chamber's
#   message to the other's clerk listing the amendments it adopted ("TO THE CLERK OF THE HOUSE: THIS IS TO INFORM YOU
#   THAT THE SENATE HAS ADOPTED THE AMENDMENTS SET OUT BELOW: AMENDMENT NO. 1 ..."), 263 of the 6,542.
# The bill's texts stay versions: "As Introduced", "Committee Substitute", "As Passed the lower|upper", "Approved by
# the Governor" (and, until the scraper fix of the same ticket is re-scraped, "Current version"). Their stage is
# untouched: the papers already have one (amendment, or for the reports note_stage's conference-or-report rule), so
# they never counted as versions with no stage; they now drop out of the comparison chain, and the next real text
# compares with the last real one (recompute dry run, Mac replica: 1,118 documents not a version, 356 comparisons
# corrected).
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:"
    r"(?:(?:committee )?amendment|substitute) no [1-9]\d*(?: (?:to|for) (?:committee )?amendment no [1-9]\d*)?"
    r"(?: \([^()]+\))*"
    r"|amendment report for (?:house|senate) (?:bill|concurrent resolution|resolution) no\. +[1-9]\d*"
    r")\Z",
    re.IGNORECASE,
)
