"""
Maine's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── Action labels (OPEN-866, PLAN-state-specific-handling §5.4) ──────────────────────────────────────────────────────


# Ramon, 2026-11-24: in Maine "passed one chamber" is the originating chamber's "PASSED TO BE ENGROSSED" vote, not
# its enactment vote. A Maine bill is passed to be engrossed by each chamber in turn (the second "in concurrence"),
# and only then enacted by both, the House first even on a Senate bill. The scraper's categorizer
# (`scrapers/me/actions.py`) gives `passage` to the enactment lines ("PASSED TO BE ENACTED", and "FINALLY PASSED" for
# a resolve or a constitutional resolution) and none to the engrossment lines, so a Senate bill's first `passage` was
# the House's enactment: the Mac replica (2026-11-24, 132nd Legislature, 2,450 bills, 44,826 actions) had 512 bills
# whose first passage was not by their own chamber, each reaching "Passed both chambers" without "Passed one chamber"
# (OPEN-672).
#
# So `passage` moves to the engrossment votes. The first chamber's engrossment is "Passed one chamber"; the second
# chamber's ("READ A SECOND TIME and PASSED TO BE ENGROSSED, in concurrence", or the House's engrossment of a Senate
# bill) is "Passed both chambers", because the stage rule reads a `passage` by the other chamber that way. The
# enactment lines lose `passage` and get no label in its place: no stage needs one (both chambers have passed the bill
# by then, and the Governor's signature or "became-law" is the next stage), and a failed enactment keeps the
# `failure` the categorizer gives it.
#
# A chamber's engrossment vote is printed two ways:
#
# * "PASSED TO BE ENGROSSED", in any of its forms ("The Bill was ...", "Under suspension of the Rules, READ A SECOND
#   TIME and ...", "Subsequently, ...");
# * "PASSAGE TO BE ENGROSSED" after the chamber agreed to it: it "RECEDED and CONCURRED to" it, "the Bill was" it, or
#   the line ends with the vote "PREVAILED". When the other chamber engrossed the bill first (often after this chamber
#   had accepted an Ought Not to Pass report), receding and concurring is this chamber's engrossment.
#
# A line that is not the chamber's vote to pass gets nothing: a motion not yet decided ("moved to INSIST on ...",
# "MOVED to RECEDE and CONCUR to ...", which the shapes above do not match), a failed one ("Motion ... to RECEDE and
# CONCUR to ... PASSAGE TO BE ENGROSSED FAILED", "FAILED PASSAGE TO BE ENGROSSED", "INSISTED to FAILURE OF PASSAGE
# ..."), a reconsideration or a line referring back to the vote ("RECONSIDER ... whereby the Bill was PASSED TO BE
# ENGROSSED", "RECEDED whereby ..."), the chamber receding from it ("RECEDE from PASSAGE TO BE ENGROSSED ...
# PREVAILED"), and a line that puts the bill aside ("TABLED ... pending PASSAGE TO BE ENGROSSED", not matched either).
# A chamber that "INSISTED" on (or "ADHERED" to) its engrossment keeps the vote it already took, so that line is not
# a new passage either: labelling it made 25 bills read "Passed one chamber" again after the other chamber's Ought Not
# to Pass (stored as `committee-failure`), each a "Failed" stage the bill then moved on from.
#
# A joint order or joint resolution has no engrossment: each chamber's single vote, "READ and PASSED" or "READ and
# ADOPTED", is its passage, and the categorizer labels it only when the line ends there with a period. The Senate
# prints its own as "On motion by Senator <name> READ and PASSED" (no period; 50 lines, each the first vote on a
# Senate order, so the House's concurrence was its first passage), with a trailing "PREVAILED", or "READ and ADOPTED in
# Joint Convention"; after a roll call it is "Subsequently, PASSED in concurrence." or "the Joint Order was PASSED."
# (10 lines in all). Those get `passage` too, but not when the words go on to an engrossment or an enactment
# ("Subsequently, PASSED TO BE ENACTED in concurrence." is the Senate's enactment). A line naming an
# amendment ("Committee Amendment "A" ... READ and ADOPTED") is the amendment's adoption, not the paper's, and gets
# nothing. Every other line and label is as given.
_ENGROSSMENT_VOTE = re.compile(
    r"\bPASSED TO BE ENGROSSED\b"
    r"|\bRECEDED and CONCURRED\b.*\bPASSAGE TO BE ENGROSSED\b"
    r"|\bwas PASSAGE TO BE ENGROSSED\b"
    r"|\bPASSAGE TO BE ENGROSSED\b.*\bPREVAIL",
    re.I,
)
_NOT_A_VOTE_TO_PASS = re.compile(r"\bwhereby\b|\bRECONSIDER|\bFAIL|\bRECEDED? from\b|\bINSIST", re.I)
_ENACTMENT = re.compile(r"\bPASSED TO BE ENACTED\b|\bFINALLY PASSED\b", re.I)
_SINGLE_VOTE = re.compile(
    r"(?:\bREAD and |\bthe (?:Joint )?(?:Order|Resolution) was |\ASubsequently,? )(?:PASSED|ADOPTED)\b(?! TO BE)", re.I
)
_AMENDMENT = re.compile(r"\bAmendment\b", re.I)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` on a chamber's vote to pass the bill to be engrossed (or a joint order's or
    resolution's single vote), none on its enactment, every other label as given."""
    text = description or ""
    labels = list(classification)
    if not _NOT_A_VOTE_TO_PASS.search(text) and (
        _ENGROSSMENT_VOTE.search(text) or (_SINGLE_VOTE.search(text) and not _AMENDMENT.search(text))
    ):
        if "passage" not in labels:
            labels.append("passage")
    elif _ENACTMENT.search(text):
        labels = [c for c in labels if c != "passage"]
    return labels


# ── Version rules (OPEN-907) ─────────────────────────────────────────────────────────────────────────────────────────


# OPEN-907: the scraper stores every paper on a bill's page as a version, and "Amendment <letter> (<filing number>)"
# papers are not the bill: each is an instruction sheet that opens with the House or Senate header and says "Amend the
# bill by striking out ..." / "Amend the amendment by ...", with a SUMMARY of what it changes. A committee amendment
# ("C-A") that rewrites most of the bill is still an instruction ("Amend the bill by striking out all of section 3 and
# inserting the following"), never a reprint of the bill. Read on the Mac replica (2026-11-26, 5,131 Maine documents):
# the 1,792 "Amendment ..." documents (1,344 bills) all carry the amendment header and an "Amend the ..." instruction
# and none is a full text (4 of them hold the words "be it enacted" only inside quoted new law); the other 3,339 are
# the bill as introduced (2,368) or the chaptered law (971, "Chapter <N>" and "ACTPS  Chapter <N>"), which are full
# texts. The bill as amended is not published as a paper before enactment, so the Chapter law is the next real version
# after "Introduced". Summarising or comparing an amendment as a version made LD 1009's summary describe the amendment, and
# put a later amendment before an earlier one (LD 2233: the Senate amendment to the committee amendment, S-659, sorted
# before the committee amendment it amends, H-1025, because the filing number is the only ordinal). Shapes: "C-A" (committee),
# "H-A"/"S-A" (floor), "S-A to C-A", "H-A to C-B" (to a committee amendment); letters run to "H-U" in the notes read.
# Their stage is untouched (note_stage's amendment rule places them); they drop out of the comparison chain, so a
# chaptered law compares with the introduced bill instead of with the last amendment paper.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\Aamendment [chs]-[a-z]+(?: to [chs]-[a-z]+)? \([a-z]+-\d+\)\Z", re.IGNORECASE
)


# ── Comparison text (OPEN-1240, OPEN-1241, OPEN-1242; found by OPEN-1234) ─────────────────────────────────────────────
#
# Every stored Maine comparison is an Introduced bill against its Chapter law (the amendment papers drop out of the
# chain, see PROCEDURAL_DOCUMENT_NOTE_PATTERN). Read on the Mac replica (2026-12-03, all 972 of them): 21.7% of the
# changed lines differ in spacing alone (the chapter law indents a paragraph's first line and pads the gap where struck
# words were taken out, the bill does not) and 15.3% are blank lines. `clean_text` takes these out of both sides before
# the two are compared; the stored text is not touched. Three patterns, one function (they only work together: the cover
# block must be gone before a line is compared, and the spacing rule is what makes a line that moved column equal to
# the one it is compared with).
#
# 1. Spacing (OPEN-1240): every line is cut to its words (runs of spaces, tabs and the page-break form feed become one
#    space, the line's own indentation goes) and blank lines are dropped. No word is touched and no line is joined to
#    another.
# 2. The chapter law's cover block and page footers (OPEN-1241; 4.2% and 2.4% of the changed lines): the lines from the
#    top of the paper to the end of the title paragraph that follows the "H.P. 1403 - L.D. 2088" line (APPROVED /
#    CHAPTER / BY GOVERNOR / PUBLIC LAW, or LAW WITHOUT GOVERNOR'S SIGNATURE, the date, STATE OF MAINE, IN THE YEAR OF
#    OUR LORD, TWO THOUSAND ..., the title), and every line that is only "Page 2 - 132LR1775(23)". The cut is by that
#    shape, not at "Be it enacted": an emergency law's preamble follows its title and is law the bill prints too. The
#    Introduced bill carries no cover (the reader keeps only its numbered lines), so it has no such line and is not cut,
#    and two chapter papers whose text starts in a budget table have none either (970 of 972 have it). A cover that is
#    not that shape (no title, or no blank line after the title) is left whole rather than cut to the end. A bare number
#    line is NOT dropped: in the cover it is the chapter number, but elsewhere it is a budget program number ("0883")
#    that is real text.
# 3. The SUMMARY (OPEN-1242; 4.5% of the changed lines): from the last line that is only "SUMMARY" to the end of the
#    paper. The Introduced bill ends with it (a statement of purpose the chapter law does not print), so every
#    comparison listed it as removed text. All 2,241 stored Introduced papers have exactly one such line, nothing after
#    it is a "Sec." line, a "Be it enacted" line or a page footer, and no chapter paper has one ("PROGRAM SUMMARY", the
#    heading in the budget acts, is another line and stays). Only an exact line counts, so the word inside a sentence
#    is never a cut point, and a paper that has a chapter cover (pattern 2) is never cut at one either.
_LD_LINE = re.compile(r"\s*[HS]\.P\. \d+ - L\.D\. \d+\s*")
_PAGE_FOOTER = re.compile(r"\s*Page \d+ - \d+LR\d+\(\d+\)\s*")
_COVER_SEARCH_LINES = 40  # the "L.D." line is on line 15 or 17 of all 970 chapter papers that have one


def _without_cover_block(lines: typing.List[str]) -> typing.Optional[typing.List[str]]:
    """`lines` without the cover block: everything up to the end of the title paragraph after the "L.D." line, which
    has to be among the first lines. None when the paper has no cover block, or when the cover is not the shape
    measured (no title, or no blank line closing the title: the cut would not know where the law starts), so nothing
    is cut."""
    for i, line in enumerate(lines[:_COVER_SEARCH_LINES]):
        if _LD_LINE.fullmatch(line):
            j = i + 1
            while j < len(lines) and not lines[j].strip():  # the blank lines before the title
                j += 1
            while j < len(lines) and lines[j].strip():  # the title, which may wrap
                j += 1
            if j == len(lines):  # no title, or no blank line after it
                return None
            return lines[j:]
    return None


def _without_summary(lines: typing.List[str]) -> typing.List[str]:
    """`lines` up to, not including, the last line that is only "SUMMARY"; all of them when there is none."""
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == "SUMMARY":
            return lines[:i]
    return lines


def _clean_me_text(text: str) -> str:
    """Maine's comparison text: the cover block of a chapter law, or the SUMMARY of a paper without one, and the page
    footers out, then every line cut to its words and the blank lines dropped."""
    lines = text.split("\n")
    without_cover = _without_cover_block(lines)
    # a chapter law never prints the SUMMARY (the statement of purpose is the bill's), so a paper with a cover keeps
    # every line it has, even one that is only "SUMMARY"
    lines = _without_summary(lines) if without_cover is None else without_cover
    lines = [line for line in lines if not _PAGE_FOOTER.fullmatch(line)]
    return "\n".join(line for line in (" ".join(line.split()) for line in lines) if line)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Maine's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`). Exactly one underscored cleaner
    is called (the manifest's `quality.diff_cleaner: clean_me_text`, read by ddp-open-states'
    check-jurisdiction-drift.py); a later Maine cleaner extends `_clean_me_text`, it does not add a second underscored
    call."""
    return _clean_me_text(prior_text), _clean_me_text(raw_text)


def readers():
    """Maine's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.al import read_without_struck_text
    from openstates.fulltext.common import extract_sometimes_numbered_pdf, extractor_for_elements_by_class

    # OPEN-871: upstream's entry for Maine is DoNotDownload for PDF (and RTF), and the archiver skips such a link
    # without a count, so the 11-24 archive "succeeded" with 0 of 5,131 versions saved. Every Maine version link is
    # an application/pdf ("getPDF.asp?paper=...", no suffix). Measured 2026-11-24 on 21 PDFs (Introduced, amendments
    # and chapters across 132R1, 132R2, 132S1): introduced bills and amendments number every body line (15-72% of the
    # lines; an introduced bill's cover page with its title and sponsor is unnumbered), while chapter laws (Public
    # Laws) have no line numbers (0-2%), so the line-numbered reader alone read a chapter to nothing. The shared
    # reader decides from the document. Maine prints deleted text struck through in all of them (a whole paragraph
    # in some), so the struck words are removed first, as for AL, GA, LA, NC, NE and NV (OPEN-560).
    # The other two entries are upstream's, kept as they were (the scraper emits no HTML or RTF link for Maine).
    return {
        "text/html": extractor_for_elements_by_class("billtextbody"),
        "application/rtf": DoNotDownload,
        "application/pdf": read_without_struck_text(extract_sometimes_numbered_pdf),
    }
