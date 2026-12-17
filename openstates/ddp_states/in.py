"""
Indiana's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

from openstates.ddp_states._stored_text import StoredTextShape

# ── Action labels (OPEN-1672) ─────────────────────────────────────────────────────────────────────────────────────────

# The scraper's categorizer (scrapers/in/actions.py) tags `failure` on any line with "failed" in it that no earlier rule
# claims, and an amendment line gets both `amendment-failure` and `failure`. The alert engine's stage reading takes
# `failure` as the bill failing, so a lost floor amendment or a lost motion made a bill read "Failed" and then move
# on to passed and signed (47 bills, 60 stage entries; `validate_bill_stages --jurisdictions in`, Mac replica,
# 2026-12-13). Indiana's 200 failure-tagged lines (Mac replica, 2026-12-13) are:
#
# * 195 "Amendment #N (<member>) failed; ..." lines (roll call, voice vote, division): a lost amendment, not the bill.
#   `amendment-failure` stays.
# * 3 SB 76 lines "Recommitted to Committee on ... pursuant to House Rule 126.4 [; ]failed[; ]": the motion to recommit
#   lost, so the bill stays where it was.
# * 1 HB 1032 "Motion to postpone indefinitely, failed Roll Call N": the motion to kill the bill lost, so the bill
#   lives (it passed the House the same day and was later defeated on Senate third reading).
# * 1 HB 1119 "Third reading: failed for lack of constitutional majority": the bill's own defeat. Stays `failure`.
#
# The same bills' real defeats, "Third reading: defeated; Roll Call N" (HB 1032 and HB 1122, Senate), carry no
# `failure` at all (the categorizer's rule is for "failed"), so the first of them read Failed only through its lost
# motion to postpone. A third reading that is defeated is the bill failing, so it gets `failure`.
_NOT_THE_BILL_FAILING = re.compile(
    r"^(Amendment\b|Recommitted to Committee\b|Motion to postpone indefinitely\b)", re.I
)
_THIRD_READING_DEFEATED = re.compile(r"^Third reading: defeated\b", re.I)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `failure` on a lost amendment, a lost motion to recommit or a lost motion to postpone
    indefinitely (they are not the bill failing); `failure` on a defeated third reading; every other label as given."""
    text = (description or "").strip()
    labels = list(classification)
    if _NOT_THE_BILL_FAILING.match(text):
        labels = [c for c in labels if c != "failure"]
    elif _THIRD_READING_DEFEATED.match(text) and "failure" not in labels:
        labels.append("failure")
    return labels


# ── Version names (OPEN-1514) ─────────────────────────────────────────────────────────────────────────────────────────

# Indiana's scraper stores the legislature's own stage name for each printing (scrapers/in/bills.py, `stageVerbose`):
# "Introduced <type>", "Engrossed <type>" and "Enrolled <type>" say their stage, and core reads those already. A
# committee's reported text is stored under the plain "<House|Senate> <Bill|Resolution> (<H|S>)", with no stage word:
# 405 of Indiana's 1,654 versions (24.5%, over the Stage 3 ceiling of 5.5%) had no stage (Mac replica, 2026-12-10):
# Senate Bill (S) 103, House Bill (S) 103, House Bill (H) 92, Senate Bill (H) 84, House Resolution (H) 6, House
# Resolution (S) 6, Senate Resolution (S) 6, Senate Resolution (H) 5. The link of each is the committee-report print
# (HB 1001: "House Bill (H)" is HB1001.02.COMH.pdf, between 01.INTR and the engrossed print; "House Bill (S)" is
# 04.COMS.pdf; SB 1: "Senate Bill (H)" is 03.COMH.pdf), the bill as a committee reported it with its amendments: an
# amendment-stage text, as Alaska's committee substitutes. All 405 are on bills that also have an "Introduced" version.
# Core reads them as that stage for Indiana only (`version_ordering.version_stage`, as for Tennessee's CURRENT_TEXT_NOTES),
# by the exact stored name.
AMENDMENT_STAGE_NOTES = frozenset(
    {
        "House Bill (H)",
        "House Bill (S)",
        "Senate Bill (H)",
        "Senate Bill (S)",
        "House Resolution (H)",
        "House Resolution (S)",
        "Senate Resolution (H)",
        "Senate Resolution (S)",
    }
)

# ── Version order (OPEN-1673) ─────────────────────────────────────────────────────────────────────────────────────────

# Indiana's versions carry no date and their names do not place them in time: the same name stands for the House's
# and the Senate's committee reports ("House Bill (H)" and "House Bill (S)" both rank as amendment texts) and the
# engrossed prints of the two chambers ("Engrossed House Bill (H)", "Engrossed House Bill (S)") rank alike, so the
# pair tied on every sort key and came out in the order the rows arrived in. Worse, the second chamber's committee
# report ranked as amendment stage, before the first chamber's engrossed print (HB 1348: 03.ENGH, then 04.COMS).
# Research Questions' measurement on the 935 bills of the 124th General Assembly (govbot copy plus the Mac replica's
# 1,654 versions, 2026-12-13): of 262 bills with two or more versions, 144 had two versions with the same sort key
# and 42 were wrong by rank whatever the input order. The legislature numbers every print in its file name
# (HB1348.01.INTR, .02.COMH, .03.ENGH, .04.COMS, .05.COMS, .06.ENGS, .07.ENRS) in the order it published them, so the
# print number orders the versions, as Georgia's document number does (OPEN-602). A version can hold two prints
# (SB 76 "Engrossed Senate Bill (S)": 04.ENGS and 07.ENGH); the text it stands for is the last file by URL
# (OPEN-578), so the largest number is its place (`version_ordering.document_number`). Nothing here touches votes or
# action labels.
VERSION_ORDER = "document"  # version_ordering.version_sort_key: the print number leads, the note's stage breaks a tie

# ── Comparison baseline (OPEN-1690) ───────────────────────────────────────────────────────────────────────────────────

# A version that holds two prints is placed by the larger one (above), but each of its files was then compared with the
# previous version's last file: HB 1002 "House Bill (H)" holds 02.COMH and 05.COMS and follows "House Bill (S)" 04.COMS,
# so 02 was compared with 04, a LATER print, and read backwards (old text as the new). 40 stored comparisons on 36 bills
# (Mac replica, 2026-12-14). With this switch on, a file's baseline is the file of the closest earlier print among the
# versions walked before it (`text_extract._print_baseline`, in both the archive and the recompute path); the first print
# has none. Every file of a version takes its baseline from earlier versions only, as before.
BASELINE_BY_PRINT = True


# ── Text reader (OPEN-1674) ───────────────────────────────────────────────────────────────────────────────────────────

# Indiana's PDF reader was upstream's `extract_sometimes_numbered_pdf`, which decides per file: more than 10% of the
# lines starting with a number -> keep only the numbered lines, otherwise keep everything. Indiana prints margin line
# numbers on its committee-report and engrossed prints and on most Introduced prints, and none on the Enrolled prints,
# so the reader flipped from print to print. Research Questions' measurement (govbot copy, 2026-12-13, OPEN-1085
# comment 32986): 1,078 of 1,268 texts read numbered (the Digest and the headers dropped, a median of 64% of the
# characters kept, HB 1025 print 04 only 700 of 7,190) and 190 plain; all 122 Enrolled prints plain; 112 of the 333
# pairs that could be built compared a numbered text with a plain one (median 74.6% of lines changed against 14.5% for
# two texts read the same way). One mode now for every print: the whole page text, with the margin line number taken
# off the front of the lines that have one. The unnumbered lines (the Digest, the headers) stay in the stored text, as
# Ramon decided (OPEN-1674, 2026-12-13: "Keep it stored, leave it out of the comparison"); only the comparison leaves
# the Digest out (`clean_text` below).
# A margin number is one or two digits, at most four columns in, followed by two or more spaces and text, or alone on
# its line (the number of an empty line). Text that starts with a number ("40 CFR 146.91 ...", "1974 (42 U.S.C. ...")
# has one space after it, and a year or an Act number has more digits, so neither matches. Checked on the 1,268 saved
# PDFs (pdftotext -layout): 0 lines match on the 122 Enrolled prints, which have no margin numbers, bar the centred page
# number that follows an Enrolled page's footer (more than four columns in).
_IN_MARGIN_NUMBER = re.compile(
    r"^(\f?)[ \t]{0,4}\d{1,2}(?:[ \t]{2,}(?=\S)|[ \t]*$)", re.M
)


def _in_without_margin_numbers(text: str) -> str:
    """`text` with the margin line number taken off the front of each line that has one, an empty line's number left as
    an empty line (a form feed stays)."""
    return _IN_MARGIN_NUMBER.sub(r"\1", text)


def readers():
    """Indiana's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.al import read_without_struck_text
    from openstates.fulltext.utils import pdfdata_to_text

    def extract_in_pdf(data: bytes, metadata: typing.Any) -> str:
        return _in_without_margin_numbers(pdfdata_to_text(data))

    # OPEN-1674: struck-out words removed by Alabama's reader, see fulltext/al.py (Indiana's deletions are drawn the
    # same way: a thin rule across the words).
    return {"application/pdf": read_without_struck_text(extract_in_pdf)}


# ── Pre-diff text cleaning (OPEN-1674) ────────────────────────────────────────────────────────────────────────────────

# Applied to a local copy of each text immediately before the two prints are compared (`text_extract.apply_prediff_
# cleaning`); the stored text is never touched by it (the running "LS/DI" footers are removed from the stored text by
# `STORED_TEXT_NOISE`, bottom of this file).
#
# 1. The Digest. Almost every Indiana print opens with a Digest (the bill's summary and its history log: "DIGEST OF HB
#    1348 (Updated January 21, 2026 3:34 pm - DI 150)", "Synopsis: ...", "January 22, 2026, amended, reported - Do
#    Pass."). It describes the bill as it stands, not the change a print made, and its date line and history grow with
#    every print, so it showed as a change in 27 of 27 pairs that had one on both sides, and its whole removal in the 8
#    pairs that end at an Enrolled print (which has none): about 4% of the changed lines over the 35 pairs of the
#    Digest sample tests (33,372 with it, 31,939 without), up to 53% of a small comparison (OPEN-1674 comment 33014).
#    Ramon decided (2026-12-13) that it stays in the stored text and is left out of the comparison only.
#    Boundary rule (tested on all 1,268 saved texts: 1,090 with a Digest, every one ends cleanly): the block starts at
#    the first line that begins "DIGEST OF "; it ends at the end of that PAGE, the line before the first later line that
#    starts with a form feed (the page break pdftotext writes; the page's footer, the last printed line of the page, is
#    inside the block and goes with it, if the text still has it); if the next non-blank line is "Digest Continued", that
#    page goes too, through its end; a page break must be found within 80 lines of the start of each part, otherwise
#    nothing is dropped. A print with no "DIGEST OF " line (178 of 1,268, every Enrolled print among them) is left as it is.
#    OPEN-1742: the block used to end at the page's footer line ("/DI <n>"). The stored text no longer holds the
#    "LS/DI" footers (`STORED_TEXT_NOISE` below), so the end is the page break, which is there with or without them (the
#    footer is always the last printed line of its page, directly before the break).
_IN_DIGEST_START = re.compile(r"^[ \t]*DIGEST OF ")
_IN_DIGEST_PAGE_WITHIN = 80


def _in_digest_bounds(
    lines: typing.List[str],
) -> typing.Optional[typing.Tuple[int, int]]:
    """(first line, last line) of the Digest block, or None when there is none or its end is not found."""
    start = next(
        (i for i, line in enumerate(lines) if _IN_DIGEST_START.match(line)), None
    )
    if start is None:
        return None

    def page_end_from(first: int) -> typing.Optional[int]:
        # the last line of the page that `first` is on: the line before the next page break
        for i in range(first + 1, min(len(lines), first + _IN_DIGEST_PAGE_WITHIN + 1)):
            if lines[i].startswith("\f"):
                return i - 1
        return None

    end = page_end_from(start)
    while end is not None:
        following = end + 1
        while following < len(lines) and not lines[following].strip():
            following += 1
        if following >= len(lines) or lines[following].strip() != "Digest Continued":
            return start, end
        end = page_end_from(following)
    return None


# 2. The page footers and page numbers. Every page of every print ends in a footer and carries its page number, and a
#    different pagination of two prints made all of them changes. Research Questions measured them on the 333 pairs
#    that could be built from the govbot copy (OPEN-1085 comment 32986): 4,098 of 177,826 changed lines (2.3%), 2,016
#    footers and 1,894 page numbers, and 15 comparisons that were at least 95% footer lines. The shapes, read on the
#    1,268 saved PDFs:
#    * the legislative-services footer: "HB 1348-LS 7011/DI 150", "EH 1048-LS 6378/DI 116", on the Introduced prints
#      with the year and "IN" in front ("2026      IN 1299-LS 6347/DI 144"), on resolutions "HR 1525/DI 140" and
#      "RR 4512/DI hf", "SJ 9-SJ 9606/DI 92", "SC 5-RC 1509/DI SM", some with the year at the end ("HR 1512/DI 140      2026"),
#      and a resolution's introduced footer without the "/DI" part ("2026      RR 3515");
#    * the Enrolled act's footer, "HEA 1424 - Concur", "SEA 71 - CC 1", "SEA 56";
#    * the page number: a line with only one to three digits, directly after a footer (or the first line of a page).
#    A line is dropped only when the whole line is one of these shapes.
#    OPEN-1742: the "LS/DI" footers are no longer in the stored text (`STORED_TEXT_NOISE` below); this rule is unchanged and
#    still needs the footer rule for the Enrolled act's footer ("HEA 1424 - Concur") and the stored texts not yet refreshed. A page
#    number after a removed footer starts with the form feed of its page, so it is dropped by the page-start branch (measured on
#    all 1,775 saved PDFs: the cleaned comparison text is identical with and without the footers).
#    The print's own title lines ("HOUSE BILL No. 1348", "A BILL FOR AN ACT ...") are the print's words and stay.
#    * the print-identity lines at the top of a page, the same measurement: whole lines that say only which print this is
#      ("Introduced Version", "Introduced", "Reprinted", "ENGROSSED", "Digest Correction"), the barcode ("*HB1001.1*",
#      "*EH1161.1*": the bill and the print's number) and the date of the print ("January 22, 2026"). They change with
#      every print and the numbered reader never kept them: once the whole page is read they were 2,096 of the 57,941
#      changed lines left in the 333 pairs after the footers, the committee reports (below) and the spaces were dealt with
#      (3.6%, the largest kind left). Dropped only among the first four non-blank lines of a page, so the same words
#      inside the bill stay.
_IN_FOOTER = re.compile(
    r"^[ \t]*(?:\d{4}[ \t]+)?(?:IN[ \t]+)?[A-Z]{1,4}[ \t]*\d+(?:[—-](?:LS[ \t]*|[A-Z]{1,4}[ \t]*)\d+)?/DI[ \t]*\S+(?:[ \t]+\d{4})?[ \t]*$"
    r"|^[ \t]*\d{4}[ \t]+(?:IN[ \t]+)?[A-Z]{1,4}[ \t]*\d+(?:[—-](?:LS[ \t]*)?\d+)?[ \t]*$"
    r"|^[ \t]*[HS]EA[ \t]+\d+(?:[ \t]*[—-][ \t]*(?:Concur|CC[ \t]+\d+))?[ \t]*$"
)
_IN_PAGE_NUMBER = re.compile(r"^\f?[ \t]*\d{1,3}[ \t]*$")
_IN_PRINT_HEADER = re.compile(
    r"^[ \t]*(?:Introduced Version|Introduced|Reprinted|ENGROSSED|Digest Correction"
    r"|\*[A-Z]{1,3}\d{1,4}(?:\.\d+)?\*"
    r"|(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4})[ \t]*$"
)
_IN_PAGE_TOP_LINES = 4


def _in_drop_page_furniture(lines: typing.List[str]) -> typing.List[str]:
    """`lines` without the page footers, the page numbers and the print-identity lines at the top of a page (see above)."""
    kept = []
    after_footer = False
    top = _IN_PAGE_TOP_LINES  # non-blank lines still to read at the top of the page
    for line in lines:
        if line.startswith("\f"):
            top = _IN_PAGE_TOP_LINES
        text = line.lstrip("\f")
        if _IN_FOOTER.match(text):
            after_footer = True
            continue
        if _IN_PAGE_NUMBER.match(line) and (after_footer or line.startswith("\f")):
            after_footer = False
            continue
        if line.strip():
            after_footer = False
            if top:
                top -= 1
                if _IN_PRINT_HEADER.match(text):
                    continue
        kept.append(line)
    return kept


# 3. The committee reports. A committee-report or engrossed print ends with the report of each committee that handled the
#    bill: a "COMMITTEE REPORT" page that restates the amendments the committee made, as instructions with the changed
#    SECTIONS' words ("Page 1, delete lines 1 through 17, begin a new paragraph and insert: ..."). It has no margin
#    numbers, so upstream's numbered reader dropped it with the rest of the unnumbered lines, and it is not the bill's text:
#    the bill's own numbered lines already carry every change. Read whole (above), a print with reports (all 329 saved
#    committee-report and engrossed prints, COMH, COMS, ENGH and ENGS; none of the 817 Introduced or 122 Enrolled
#    prints) put hundreds of lines in the comparison of the print before it and the print after it (HB 1342, print 01 to
#    02: 503 changed lines read the numbered way, 1,026 read whole with the reports left in; HB 1210 print 02 to 04:
#    6,706 and 34,117; over the 333 pairs 166,110 changed lines before this ticket, 307,058 read whole, 57,941 with the
#    reports cut and the footers and spaces dealt with). The reports are always at the end (no margin-numbered line
#    follows the first "COMMITTEE REPORT" line in any of the 1,268 PDFs). The block starts at the first line that is only
#    "COMMITTEE REPORT" and that opens a page (the line before it is a page number) or follows a rule of underscores (a
#    report that starts mid-page, after a note: SB 7 print 03): in all 329 PDFs with a report the first such line is the
#    first "COMMITTEE REPORT" line. It runs to the end of the text. The same words inside a line, or on a line of their
#    own in the middle of the bill's text, are not a report.
_IN_COMMITTEE_REPORT = "COMMITTEE REPORT"
_IN_RULE = re.compile(r"^[ \t]*_{3,}[ \t]*$")


def _in_committee_report_start(lines: typing.List[str]) -> typing.Optional[int]:
    """The index of the line that opens the committee reports at the end of a print (the rule of underscores above the
    heading, when it has one), or None."""
    previous = None  # the index of the last non-blank line
    for i, line in enumerate(lines):
        if " ".join(line.split()) == _IN_COMMITTEE_REPORT and previous is not None:
            if _IN_PAGE_NUMBER.match(lines[previous]):
                return i
            if _IN_RULE.match(lines[previous]):
                return previous
        if line.strip():
            previous = i
    return None


def _clean_in_text(text: str) -> str:
    """Indiana's pre-diff cleaner: the Digest, the committee reports and the page footers and page numbers dropped, each line's leading and
    repeated spaces collapsed, so a line read from a numbered page (its margin number taken off) and the same line read
    from an unnumbered Enrolled page (its indent kept) are the same line, and the empty lines dropped (the whole page
    text has them where upstream's numbered mode kept none: 2,284 of 12,330 changed lines on the 35 sample pairs)."""
    lines = text.split("\n")
    bounds = _in_digest_bounds(lines)
    if bounds is not None:
        lines = lines[: bounds[0]] + lines[bounds[1] + 1 :]
    report = _in_committee_report_start(lines)
    if report is not None:
        lines = lines[:report]
    collapsed = (" ".join(line.split()) for line in _in_drop_page_furniture(lines))
    return "\n".join(line for line in collapsed if line)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Indiana's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`, OPEN-1674)."""
    return _clean_in_text(prior_text), _clean_in_text(raw_text)


# ── Stored-text noise (rule C6; openstates/ddp_states/_stored_text.py; OPEN-1742) ──────────────────────────────────────
# Whole lines of exact debris the PDF reader leaves in the STORED text: the Legislative Services Agency's running footer,
# printed at the bottom of every page, Digest pages included ("HB 1231—LS 6858/DI 153": the bill's code and number, an em
# dash, the LS draft number, "/DI" and the draft's revision number; on the Introduced prints the year and "IN" take the
# code's place: "2026      IN 1011—LS 6005/DI 104", all on one line). Offline proof on the Mac replica, 2026-12-17: 31,009
# lines of this family in 1,775 PDF documents, every one a whole line (scripts/stored_text_noise_proof.py).
# Only the digit-suffixed forms are listed. A resolution's footer ends in the drafter's initials ("RR 3508/DI JR"): 442
# lines, left stored (a list of initials would be a list of names, and the pre-diff cleaner still drops them).
# The Digest cut above no longer reads the footer (it ends at the page break), and `_in_drop_page_furniture` keeps its
# own footer rule, so a stored text with or without these lines compares the same.
STORED_TEXT_NOISE = {
    "application/pdf": (
        StoredTextShape(
            "ls_di_footer",
            re.compile(
                r"(?:(?:HB|SB|EH|ES) \d{1,4}|\d{4} +IN \d{1,4})—LS \d{1,4}/DI \d{1,3}"
            ),
            ("hb", "sb", "eh", "es", "in", "ls", "di"),
        ),
        StoredTextShape(
            "resolution_footer",
            re.compile(
                r"(?:\d{4} +)?(?:HR|SR|HC|SC|HJ|SJ|RR|DR|RC) \d{1,4}(?:—(?:HR|HC|HJ|SJ|RC|RR|DR) \d{1,4})?/DI \d{1,3}(?: +\d{4})?"
            ),
            ("hr", "sr", "hc", "sc", "hj", "sj", "rr", "dr", "rc", "di"),
        ),
    ),
}
