"""
Connecticut's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Version names (OPEN-1517) ─────────────────────────────────────────────────────────────────────────────────────────

# Connecticut's scraper names each version after the text of its link on the bill page (scrapers/ct/bills.py: links under
# /TOB/ "text of bill", /FC/ "file copy" and /ACT/), and the link's file name says which revision it is
# (2026HB-05001-R00-HB.PDF: R00 the first text, R01 and up the committee's later texts). 2,565 of CT's 3,099 versions
# (82.8%, over the Stage 3 ceiling of 5.5%) had no stage (Mac replica, 2026-12-10, the 2026 session). Read there, link
# by link:
#   introduced (the R00 text; every one of these names is only ever R00): "Raised Bill" (752), "Proposed Bill" (324),
#     "Governor's Bill" (28), "New Bill" (3), and the resolutions and nominations, "<House|Senate> [Joint|Constitutional]
#     Resolution", "<House|Senate> [Joint] Nomination", "Joint Convention Resolution" (209 together).
#     "Governor's Bill" had a stage already, the wrong one (core's "governor" rule: final passage), so this is the one
#     name here that CHANGES a stage.
#   amendment (a committee's report; R01 and up): "<committee code> Joint Favorable" (and "... Joint Favorable
#     Change of Reference", "... Joint Favorable Resolution", "... <House|Senate> Favorable Resolution"), the same texts
#     as the "... Joint Favorable Substitute" names core already reads as amendment-stage; "Committee Bill" (13, all R01
#     on a bill whose R00 is its "Proposed Bill": the committee's rewrite of it, not a first text); "File No. <n>" (761,
#     the /FC/ file copy, printed after the committee's favorable report: 695 of the 697 bills that have one have a
#     "Joint Favorable" too), ranked just after it.
#   enacted: "Special Act No. <yy>-<n>" (34), as "Public Act No. <yy>-<n>" already is.
# Exact shapes only: any other name (including a committee code that is not two to four capital letters) stays
# unstaged, never guessed. `version_ordering.version_stage` reads this for Connecticut only (`version_note_stage`).
_COMMITTEE = r"[A-Z]{2,4}"
_INTRODUCED = re.compile(
    r"Raised Bill|Proposed Bill|Governor's Bill|New Bill"
    r"|(?:House|Senate) (?:Joint |Constitutional )?Resolution"
    r"|(?:House|Senate) (?:Joint )?Nomination"
    r"|Joint Convention Resolution"
)
_COMMITTEE_REPORT = re.compile(
    rf"{_COMMITTEE} Joint Favorable(?: Change of Reference| Resolution)?"
    rf"|{_COMMITTEE} (?:House|Senate) Favorable Resolution"
    r"|Committee Bill"
)
_FILE_COPY = re.compile(r"File No\. (\d+)")
_SPECIAL_ACT = re.compile(r"Special Act No\. \d{2}-\d+")


# OPEN-1658: a bill reported out of both chambers has two file copies ("File No. 673", then "File No. 758": HB 5572's
# dated actions say FILE NO. 673 on 2026-04-16 and FILE NO. 758 on 05-01), and the first rule gave every one the same
# place (amendment, 0.5), so they tied and came out in whatever order the database returned them: reversed on all 62
# bills of the 2026 session that have two or more (Mac replica, 2026-12-13). A file number is issued in sequence as the
# files are printed, so the later copy has the larger number: on all 62 bills the numbers in ascending order are also
# the order of the dated FILE NO. actions. The number goes into the ordinal as a fraction (the largest file number in
# 2026 is 761, far under the scale), which keeps the copies after every committee report (0.0) in the amendment stage
# and makes no other name move.
_FILE_NUMBER_SCALE = 100_000


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """Connecticut's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_ENACTED, STAGE_INTRODUCED

    if _INTRODUCED.fullmatch(note):
        return (STAGE_INTRODUCED, 0.0)
    if _COMMITTEE_REPORT.fullmatch(note):
        return (STAGE_AMENDMENT, 0.0)
    file_copy = _FILE_COPY.fullmatch(note)
    if file_copy:
        # OPEN-1658: the file number is the order (see `_FILE_NUMBER_SCALE`)
        return (STAGE_AMENDMENT, 0.5 + int(file_copy.group(1)) / _FILE_NUMBER_SCALE)
    if _SPECIAL_ACT.fullmatch(note):
        return (STAGE_ENACTED, 0.0)
    return None


# ── Bill text from the PDFs (OPEN-1531; replaces upstream's entry in openstates/fulltext/__init__.py) ─────────────────

# Upstream's Connecticut entry is `"application/pdf": DoNotDownload` (from when the scraper also offered HTML), and the
# archiver skips such a link without counting it: the first Connecticut archive (2026-12) checked 1,283 bills and
# "fetched=0 skipped=0". All 3,099 Connecticut version links are application/pdf on www.cga.ct.gov (Mac replica,
# 2026-12-10), so none was ever read. Measured 2026-12-10 on six real PDFs with pdftotext -layout (the shared
# `pdfdata_to_text`): a Raised Bill (HB 5001, 53 pages), a Governor's Bill (HB 5031), a House Joint Resolution (HJ 3), a
# committee's Joint Favorable text (SB 289 R02), a file copy (HB 5002, File No. 372) and a Public Act (PA 26-3).
#   * A bill, resolution or file copy numbers its body lines in the margin (up to four digits, running on across pages:
#     "1038   (a) of section 9-7b ..."), and a Governor's Bill numbers its appropriation tables "T1", "T2", ... (a table
#     row's second line, "PUBLIC PROTECTION", has no number). A Public Act has no numbers at all. The shared
#     `extract_sometimes_numbered_pdf` read the Governor's Bill as unnumbered (its "T" rows are not digits, 3 of 378 lines
#     in 10%) and so left its margin numbers in, and read every numbered document down to the numbered lines alone.
#   * Every page after the first starts with the running title ("Raised Bill No. 5001", "Substitute House Bill No. 5044",
#     "sHB5002   File No. 372") and every page ends with a footer ("LCO No. 2792   1 of 53", "LCO   1 of 4",
#     "sHB5002 / File No. 372   1", "Public Act No. 26-3   23 of 23"). They are dropped at the page edge only, by exact
#     shape, so the first page's title (a Public Act's own first line) stays.
#   * A bill's body is followed by the legislature's own back matter, none of it law: the effective-date table that opens
#     with "This act shall take effect as follows and shall amend the following sections:", then the statement of purpose,
#     the committee's vote list, the fiscal note and bill analysis (a file copy's runs to 15 pages and its tables contain
#     numbers). The body ends after that sentence's table (OPEN-1767; the rest is back matter). A resolution has none, a
#     Public Act has none.
#   * Deleted law is printed in square brackets and new law underlined (a drawn rule, not text); neither is touched, as
#     for every bracket state (no struck-out words exist here, so Alabama's reader is not used).
# A numbered document keeps its numbered body lines with the number taken off, and the unnumbered lines inside the body
# (a table row's continuation); the cover block above the body (committee, sponsors, LCO number) is not text of the
# law, as upstream's numbered-line readers leave it out. An unnumbered document (a Public Act) is kept whole.
# Re-measured on 20 PDFs in all (2026-12-10; House and Senate raised bills, committee/Joint Favorable texts up to R03,
# Governor's Bills with tables, file copies from both chambers, House and Senate resolutions, a Joint Convention
# resolution, nominations, a Special Act and a Public Act): every numbered one had one running title per page after the
# first and one footer per page, and its body ended at "This act shall take effect as follows" (the numbered lines after
# it are fiscal-note tables); a file copy and the committee text of the same bill read to the same text (HB 5002, 61,648
# characters each). An Act's cover is left out so its text starts where the bill's does; Special Acts have the Public
# Act's footer. Not measured: the Joint Favorable R02 of a resolution, a Public Act with a table.
# OPEN-1767: the effective-date table is law-adjacent content a reader needs (a Section that amends an existing statute prints
# its date only there: SB 87's Section 4 says "January 1, 2027" nowhere else), and 0 of 3,099 stored documents carried it. The
# body now ends after the table: the sentence, its wrapped line and the rows under it are kept; what the legislature prints
# next (the Statement of Legislative Commissioners, the statement of purpose, the committee's vote line, the fiscal note) is
# still left out, as is everything else this reader dropped.
# OPEN-1536: the first full archive (3,099 documents) showed what those 20 PDFs had not. Joint Favorable texts print the
# footer as "LCO1 of 2" (no space) or "LCO 3609   1 of 1" (no "No."); a Public Act's "AN ACT ..." title can run to 9 lines;
# a short bill or resolution whose cover and sponsor list outnumber its margin-numbered lines fell under the ten per cent
# rule and was kept whole, as an Act (its margin numbers, effective-date table and fiscal note stayed); a file copy of a
# resolution has no effective-date sentence, its body ends at the committee's vote line and the fiscal note; a Proposed Bill
# ends in "Statement of Purpose:"; an Act ends in "Governor's Action: Approved ...". Every rule is an exact line shape.
_MARGIN_NUMBER = re.compile(r"\s*(?:T\d{1,4}|\d{1,4})(?:\s{2,}|\s*$)")
_NUMBERED_RATIO = 0.10  # the shared reader's threshold for "this document numbers its lines"
_BODY_END = "This act shall take effect as follows"
# OPEN-1767: the table that sentence opens is kept (see `_effective_date_table`): its rows start with "Section 4" or
# "Sec. 4" ("Sec. 4        January 1, 2027              38a-479b(c)")
_TABLE_ROW = re.compile(r"(?:Sections?|Secs?\.) +\d")
_TABLE_SENTENCE_LINES = 2  # the sentence ("... and shall amend the following sections:") wraps to 2 lines in a real PDF
# a row's cell that wraps (a long list of statutes) continues on the next line in its own column, far right of the row's
# start; unknown text under the last row, at the row's own indent, is not part of the table
_WRAPPED_CELL_INDENT = 6
_ACT_COVER_END = "Assembly convened:"  # the last line of an Act's cover, as of a bill's, before "Section 1."
# a Public Act's cover (title lines, the act's number, "AN ACT ..." which runs to 8 lines or more) is under this many lines
# (OPEN-1536: 12 left two Public Acts' covers in; the 20 real PDFs and 3,099 stored texts end it at filled line 4 to 13)
_ACT_COVER_LINES = 30
# a numbered document's first body line carries the margin number 1 (OPEN-1536: a short bill or resolution whose cover and
# sponsor list outnumber its ten per cent of numbered lines was read as an Act: numbers, back matter and all)
_FIRST_MARGIN_LINE = re.compile(r"\s*1\s{2,}\S")
# a Proposed Bill's (unnumbered) and a Raised Bill's last element: the statement's text, then at most the bracket note
_STATEMENT_OF_PURPOSE = "Statement of Purpose:"
# a file copy's back matter after the body of a resolution (it has no effective-date sentence): the committee's vote line
# ("APP         House Favorable", "JUD         Joint Favorable Subst.") and the fiscal note that opens with this sentence
_FISCAL_NOTE = "The following Fiscal Impact Statement and Bill Analysis are prepared"
_COMMITTEE_VOTE = re.compile(r"[A-Z]{2,4} {2,}(?:House|Senate|Joint) Favorable(?: Subst\.)?")
_GOVERNORS_ACTION = "Governor's Action:"
_GOVERNORS_ACTION_LINE = re.compile(
    r"\s*(?:Approved (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}"
    r"|Line Item Vetoed by the Governor: .+)\s*"
)
_PAGE_HEADER = re.compile(
    r"\s*(?:[A-Za-z']+ )+(?:Bill|Resolution) No\. +\d+\s*|\s*s?[HS][BJR]\d+ +File No\. \d+\s*"
)
# "LCO", "LCO No. 3288" and "LCO 3609" (no "No.") before the page, and no space at all when the page sits against the "LCO"
# ("LCO1 of 2": 851 lines in 238 committee texts, OPEN-1536)
_PAGE_FOOTER = re.compile(
    r"\s*(?:LCO(?: No\.)?(?: *\d+)? *\d+ of \d+|(?:Public|Special) Act No\. \d+-\d+ +\d+ of \d+)\s*"
    r"|\s*s?[HS][BJR]\d+ / File No\. \d+ +\d+\s*"
)


def clean_connecticut_pdf_text(text: str) -> str:
    """`pdftotext -layout` text of a Connecticut bill PDF without its running titles and page footers, its margin line
    numbers and its back matter (see above)."""
    lines: typing.List[str] = []
    for number, page in enumerate(text.split("\f")):
        page_lines = page.split("\n")
        filled = [i for i, line in enumerate(page_lines) if line.strip()]
        if not filled:
            continue
        drop = set()
        if number > 0 and _PAGE_HEADER.fullmatch(page_lines[filled[0]]):
            drop.add(filled[0])
        if _PAGE_FOOTER.fullmatch(page_lines[filled[-1]]):
            drop.add(filled[-1])
        lines.extend(line for i, line in enumerate(page_lines) if i not in drop)

    filled_lines = [line for line in lines if line.strip()]
    numbered = [i for i, line in enumerate(lines) if _MARGIN_NUMBER.match(line)]
    # numbered: over ten per cent of the lines, or the document's first margin number is a plain 1 (a body numbers from 1)
    is_numbered = bool(filled_lines) and (
        len(numbered) / len(filled_lines) > _NUMBERED_RATIO
        or (bool(numbered) and bool(_FIRST_MARGIN_LINE.match(lines[numbered[0]])))
    )
    if not is_numbered:
        # an Act (unnumbered): its cover ("Substitute House Bill No. 5044", "Public Act No. 26-3", "AN ACT ...", "Be it
        # enacted ... Assembly convened:") is left out as a numbered bill's is, so the Act's text starts at "Section 1."
        # like the bill's last text does (the stored comparison of the two then shows no cover lines as added). Only when
        # that last cover line is found within the first lines; otherwise the document is kept whole. What ends an Act ("Governor's
        # Action: Approved ...") and a Proposed Bill ("Statement of Purpose:") is not law either (OPEN-1536).
        for line in filled_lines[:_ACT_COVER_LINES]:
            if line.strip() == _ACT_COVER_END:
                lines = lines[lines.index(line) + 1 :]
                break
        for i, line in enumerate(lines):  # a Proposed Bill has no margin numbers: 326 of them end in the statement
            if line.strip() == _STATEMENT_OF_PURPOSE:
                lines = lines[:i]
                break
        return "\n".join(_without_governors_action(lines)).strip("\n")

    end = len(lines)
    for i in range(numbered[0], len(lines)):
        body_line = _without_margin_number(lines[i])  # unnumbered in all six PDFs
        if body_line.startswith((_BODY_END, _FISCAL_NOTE)) or body_line == _STATEMENT_OF_PURPOSE:
            end = i
            break
    body = []
    for line in lines[numbered[0] : end]:
        if not line.strip():
            continue
        body_line = _without_margin_number(line)
        if body_line:  # a table's empty numbered row ("T2") has nothing left
            body.append(body_line)
    if end < len(lines) and _without_margin_number(lines[end]).startswith(_BODY_END):
        body.extend(_effective_date_table(lines, end))
    if end < len(lines) and _without_margin_number(lines[end]).startswith(_FISCAL_NOTE):
        # the vote line just before the fiscal note is not law either
        while body and _COMMITTEE_VOTE.fullmatch(body[-1]):
            body.pop()
    return "\n".join(body)


def _without_margin_number(line: str) -> str:
    """The line without its margin number, taken off the start only: a table row with no margin number
    ("8,645,124   20,086,113") keeps every figure (OPEN-1536: an unanchored substitution took "124   " out of such a row)."""
    match = _MARGIN_NUMBER.match(line)
    return (line[match.end() :] if match else line).strip()


def _effective_date_table(lines: typing.List[str], start: int) -> typing.List[str]:
    """The effective-date table that opens at `lines[start]` ("This act shall take effect as follows and shall amend the
    following sections:", which may wrap to a second line, then one row per section: "Sec. 4   January 1, 2027   38a-479b(c)")
    as lines, without margin numbers. It ends at the first line that is neither a row nor, right under a row, a line
    indented further than the row (a cell that wraps), so unknown text is never kept: what follows the table (the Statement
    of Legislative Commissioners, the statement of purpose, the vote line, the fiscal note) stays out. A sentence that does
    not end in a colon within `_TABLE_SENTENCE_LINES` lines, or meets a row or back matter first, gives nothing, so the
    document ends where it always did (OPEN-1767)."""
    sentence: typing.List[str] = []
    rest = start
    while rest < len(lines) and len(sentence) < _TABLE_SENTENCE_LINES:
        if lines[rest].strip():
            if sentence and (_TABLE_ROW.match(lines[rest].strip()) or _is_back_matter(_without_margin_number(lines[rest]))):
                return []
            sentence.append(_without_margin_number(lines[rest]))
            if sentence[-1].endswith(":"):
                break
        rest += 1
    if not sentence or not sentence[-1].endswith(":"):
        return []
    table = list(sentence)
    row_indent = -1  # the indent of the row just above, -1 when the line above is not a row
    for line in lines[rest + 1 :]:
        text = _without_margin_number(line)
        if not text:
            row_indent = -1
            continue
        indent = len(line) - len(line.lstrip())
        if _TABLE_ROW.match(text):
            row_indent = indent
        elif row_indent >= 0 and indent >= row_indent + _WRAPPED_CELL_INDENT:
            row_indent = -1  # the second line of a row whose cell wraps, in the cell's own column: one line only
        else:
            break
        table.append(text)
    return table


def _is_back_matter(text: str) -> bool:
    return text.startswith(("Statement of ", _FISCAL_NOTE, _BODY_END)) or bool(_COMMITTEE_VOTE.fullmatch(text))


def _without_governors_action(lines: typing.List[str]) -> typing.List[str]:
    """An Act's lines without the closing "Governor's Action:" block, only when every line after that heading is one of the
    two shapes seen (the date it was approved, a line-item veto); any other line after it keeps the whole block."""
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == _GOVERNORS_ACTION:
            tail = [line for line in lines[i + 1 :] if line.strip()]
            if tail and all(_GOVERNORS_ACTION_LINE.fullmatch(line) for line in tail):
                return lines[:i]
            break
    return lines


def readers():
    """Connecticut's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.common import extract_from_p_tags_html
    from openstates.fulltext.utils import pdfdata_to_text

    def read_connecticut_pdf(data, metadata):
        return clean_connecticut_pdf_text(pdfdata_to_text(data))

    # upstream's HTML entry is kept (the scraper emits no HTML link today: 0 of 3,099)
    return {"text/html": extract_from_p_tags_html, "application/pdf": read_connecticut_pdf}
