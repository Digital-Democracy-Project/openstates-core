"""
Ohio's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import string
import typing

# ── Reader choice (OPEN-993; adds Ohio's `text/html` entry, which upstream does not have) ────────────────────────────

# Every Ohio bill version carries two links from the legislature's own API: `.../legislation/<bill>/<version>/pdf/` and
# `.../html/`, the same paper as a web page. The probe (2026-10-31, gate C) failed on it: no
# `CONVERSION_FUNCTIONS['oh']['text/html']`. The page is a whole document, not a fragment: LibreOffice's HTML export of
# the legislature's Word file (the `<body>` holds the bill and nothing else: no navigation, scripts or footer). Read on
# 26 real versions (GET, 1 s apart, 2026-11-29): HB 10 with all 6 versions, SB 1 (136th) all 6, SB 2 (136th) 3 of its 6,
# HCR 1, HJR 1, SJR 1, HB 96 (the operating budget: introduced, 22 MB, and enrolled, 30 MB), and HB 1 and SB 1 (3
# versions) of the 135th General Assembly.
#
# * The body's children are `<p>` (one printed paragraph each: a section heading, a division, a sentence; the section
#   number "Sec. 3715.60." is inside the paragraph) and `<table>`. Nothing else was seen; any other element raises.
# * There are no margin line numbers, no page numbers and no running headers in the HTML (the PDF has them; its reader
#   removes the line numbers by position). The first paragraph is the version's label ("As Reported by the House
#   Agriculture Committee"), then "136th General Assembly", the bill number and the sponsors. They are kept, as the
#   PDF reader keeps them. The HTML holds every word of the bill: against the PDF's raw text (page headers, page
#   numbers and line numbers aside) the only differences were the PDF's line-end hyphen breaks. The PDF READER
#   (`extract_line_post_numbered_pdf`, no longer used for Ohio, OPEN-999) is the worse source on 6 versions compared: it
#   returned 5,482 of 7,479 words for HB 10 As Reported, 1,091 of 12,537 for HB 10 As Enrolled and 34 of 126 for HCR 1
#   As Enrolled.
# * Struck words (matter being repealed) are `<strike>`; new matter is `<u>`. Ohio prints a revised code section in full
#   with the old words struck and the new ones underlined (not as a clean comparison). Struck words are taken out, as
#   Kansas's, Mississippi's and Washington's readers do, so the text reads as the paper reads once amended (the PDF
#   reader keeps them, as it keeps struck words for every state it reads: it cannot see the strike). Underlined words
#   stay. Those two were the only change markers in all 26 pages (no `<s>`, `<del>`, `<ins>`, no `line-through`).
# * Tables are of two kinds. A table pasted from a spreadsheet (SB 2's renewable-energy schedule, HB 1's and SB 1's tax
#   and rate tables, HB 96's pay ranges: 351 of the 400 tables seen) carries the spreadsheet's own frame: a first row of
#   empty, "1", "2", ... and a first column "A", "B", ... That frame is not in the bill, so it is taken out by
#   structure, and only when BOTH the row and the column are exactly that. A real Word table (the ballot wording in HB
#   96: 49 of the 400, two columns, no frame) keeps every cell. A row is one line, its cells separated by a space.
#
# * Everything inside the body was one of 12 elements, on all 35 pages: p, table, tr, td, col, b, u, strike, i, font,
#   span, br (`font`, `span`, `b`, `i`, `br` are formatting only). That list is the check: any other element (a `<s>`,
#   `<del>` or `<ins>` that would mark change differently, a `<caption>`, `<thead>`, `<tbody>`, `<th>`, a link, an
#   image) is a page this was not measured on, and it raises rather than keep struck words or drop a table's part.
#
# * OPEN-1298 (Mac replica and the saved pages, 2026-12-10): 22 of the 5,058 Ohio pages came out empty because they hold
#   three more things, all of them layout and none of them bill text. (1) `<sup>` on 8 resolution pages (SR 454, SCR 10,
#   HCR 6: the "th" of "136th General Assembly" on the first lines); it is formatting, like `<b>`. (2) A header container,
#   `<div title="header">`, the first child of the body on all 13 "As Enrolled" pages of simple resolutions (HR 13, 60, 87,
#   101, 139, 147, 227, 243, 304, SR 21, 22, 68, 271): LibreOffice's export of the Word page header, which holds one empty
#   paragraph. It is skipped, and only when it is that container and holds no text (a header with words in it raises
#   instead of being dropped). (3) HTML comments, 3 in HB 96's "As Reported by the House Finance Committee" (the
#   drafters' notes, "Only reason I'm retaining this section ..."): not text of the bill, left out. Before this, each of
#   the 22 failed the check below and was stored as an error with no text.
#
# A page whose body holds anything but those, or that gives no text, is a layout this does not read: it raises, so the
# archive step fails loudly (as upstream's element helpers do) rather than store something else as the bill.
_BODY = "//body"
_KNOWN = {"p", "table", "tr", "td", "col", "b", "u", "strike", "i", "font", "span", "br", "sup"}
_LETTERS = list(string.ascii_uppercase)


def _column_name(i: int) -> str:
    """A spreadsheet row's letter: A..Z, then AA, AB, ..."""
    return _LETTERS[i] if i < 26 else _LETTERS[i // 26 - 1] + _LETTERS[i % 26]


def _words_of(el: typing.Any) -> str:
    """The element's text without anything inside a `<strike>`."""
    for struck in el.xpath(".//strike"):
        struck.drop_tree()  # keeps the tail
    return el.text_content()


def _lines(texts: typing.Iterable[str]) -> typing.List[str]:
    cleaned = (" ".join(text.replace("\xa0", " ").split()) for text in texts)
    return [line for line in cleaned if line]


def _table_rows(table: typing.Any) -> typing.List[typing.List[typing.Any]]:
    rows = [row.xpath("./td") for row in table.xpath("./tr")]
    assert rows, "a table without rows"
    first_row = [" ".join(c.text_content().split()) for c in rows[0]]
    first_col = [" ".join(row[0].text_content().split()) if row else None for row in rows[1:]]
    framed = (
        first_row[:1] == [""]
        and first_row[1:] == [str(i) for i in range(1, len(first_row))]
        and first_col == [_column_name(i) for i in range(len(first_col))]
    )
    if framed:  # the spreadsheet's column numbers and row letters
        return [row[1:] for row in rows[1:]]
    return rows


# ── Pre-diff cleaning: the version-name line (OPEN-1507) ─────────────────────────────────────────────────────────────

# The first line of every Ohio text is the version's own name, printed by the legislature at the top of each print:
# "As Introduced", "As Adopted by the House", "As Reported by the Senate Judiciary Committee", "As Offered" (the HTML
# reader keeps it, see above). It names the print, it is not a word of the bill, and it differs between every two
# versions, so every stored comparison listed it as a changed line (a "-As Introduced" / "+As Adopted by the House"
# pair). 1,118 of Ohio's 2,331 stored comparisons (48%, Mac replica, 2026-12-10) change nothing else, and LegBot shows
# an empty comparison as "This version makes no change to the law text." (OPEN-992). The comparison text now leaves that
# line out; the stored text is not changed. Only line 1 is looked at, and only when it has this shape: all 71 distinct
# first lines on the replica that start "As " (5,058 documents measured) do, and a first line of another shape (the 149
# documents that start "(136th General Assembly)", or a sentence that starts "As reported by ...") is kept: the shape
# is exact (capitalised status, "by/to/in the", House, Senate, a committee name or the Committee of Conference, nothing
# after it), so a label Ohio adds later stays in the comparison, visible, until it is added here. No other line is touched, so a version that changes its
# sponsors, its title or its law keeps every one of those changed lines.
_VERSION_NAME_LINE = re.compile(
    r"As (?:Introduced|Offered|Enrolled|Engrossed"
    r"|(?:Adopted|Passed|Concurred|Reconsidered and Passed) by the (?:House|Senate)"
    r"|(?:Reported|Re-[Rr]eported|Re-Referred|Referred|Pending|Recommitted) (?:by|to|in) the"
    r" (?:Committee of Conference|(?:House|Senate)(?: [A-Za-z,&' -]+? Committee)?))"
)


def _clean_oh_text(text: str) -> str:
    """Ohio's comparison text: the text without its first line when that line is the version's name (OPEN-1507)."""
    first, _, rest = text.partition("\n")
    return rest if _VERSION_NAME_LINE.fullmatch(first.strip()) else text


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Ohio's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`, OPEN-1507). Exactly one
    underscored cleaner is called (the manifest's `quality.diff_cleaner: clean_oh_text`, read by ddp-open-states'
    check-jurisdiction-drift.py); a later Ohio cleaner extends `_clean_oh_text`, it does not add a second underscored
    call."""
    return _clean_oh_text(prior_text), _clean_oh_text(raw_text)


def readers():
    """Ohio's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from lxml import etree, html

    from openstates.fulltext import DoNotDownload

    def extract_oh_html(data: bytes, metadata: typing.Any) -> str:
        bodies = html.fromstring(data).xpath(_BODY)
        # As upstream's element helpers: fail if the page is not the one this reads.
        assert len(bodies) == 1, f"{len(bodies)} matches for {_BODY}"
        [body] = bodies
        assert not (body.text or "").strip(), "text directly in the page body"
        headers = [c for c in body if c.tag == "div" and c.get("title") == "header"]
        for header in headers:
            assert not header.text_content().strip(), "text in the page header"
        unknown = {
            el.tag
            for el in body.iterdescendants()
            if el.tag is not etree.Comment and el not in headers and el.tag not in _KNOWN
        }
        assert not unknown, f"elements this was not measured on: {sorted(map(str, unknown))}"
        lines: typing.List[str] = []
        for child in body:
            if child.tag is etree.Comment or child in headers:
                pass
            elif child.tag == "p":
                lines += _lines([_words_of(child)])
            elif child.tag == "table":
                for row in _table_rows(child):
                    lines += _lines([" ".join(_words_of(cell) for cell in row)])
            else:
                raise AssertionError(f"unexpected <{child.tag}> in the page body")
            assert not (child.tail or "").strip(), "text between the paragraphs"
        assert lines, "no text in the page body"
        return "\n".join(lines)

    # OPEN-999 (Ramon, 2026-11-29: "Skip PDFs, HTML only"): the web page is the only text source. Every one of the 350
    # versions measured has both links, and the PDF reader (upstream's `extract_line_post_numbered_pdf`) loses most of a
    # current bill (see above), so the PDF is not downloaded, as South Dakota's `text/html` and Alaska's PDF are. A
    # version with no web page would now come out with no text (a gap) instead of a partly read PDF; none was seen in
    # 350.
    return {"application/pdf": DoNotDownload, "text/html": extract_oh_html}


# ── A resolution's adoption comes after its committee's report (OPEN-1452) ──────────────────────────────────────
#
# `note_stage` gives "As Adopted by the House" / "... Senate" (chamber passage, 0.0; OPEN-720, the names Michigan has)
# and "As Reported by the <chamber> <committee> Committee" (chamber passage, 0.25), so in a resolution the committee
# reports and the chamber then adopts, the adoption sorted BEFORE the report: the opposite of the legislature's own
# order (the version links run .../00_IN, 01_RS, 02_AS). The stored comparison then ran Adopted -> Reported, and a
# summary of it would describe the change backwards. Read on the Mac replica (2026-12-10, core d8719e90, all 5,036
# stored Ohio versions of 2,331 bills): 23 comparisons were Adopted -> Reported in one chamber (HR 13, HR 25, SCR 1,
# SCR 7, HCR 8, ...), and 10 concurrent resolutions that both chambers' committees report (HCR 7, 13, 20-23, SCR 2, 3,
# 5, SJR 10) had the two adoptions ahead of both reports (3 of their version-link pairs out of order, 1 after this
# rule).
#
# So for Ohio only, an adoption ranks 0.3: after every 0.25 (reported, passed, re-referred) of its stage, before "As
# Enrolled" (the next stage). Only the order changes: the note's stage stays chamber passage, so the Stage 3 gate and
# the lineage are as before. A flat 0.3 for both chambers does not put the origin chamber's adoption ahead of the
# other chamber's committee report (the 10 resolutions above still have one pair out of order); a chamber-aware rank
# was tried and made 131 other bills worse, because "As Passed by the <other chamber>" keeps 0.25, so it is not built.
# Michigan's and Vermont's adoptions are unchanged: they are the shared note_stage's, and this function is read for
# Ohio alone.
_ADOPTION_NOTES = frozenset({"as adopted by the house", "as adopted by the senate"})
_ADOPTION_ORDINAL = 0.3


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Ohio's (stage, ordinal) for `version_ordering.version_sort_key`: an adoption after the reports; None keeps
    `note_stage`'s."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_CHAMBER_PASSAGE

    if note.lower() in _ADOPTION_NOTES:
        return (STAGE_CHAMBER_PASSAGE, _ADOPTION_ORDINAL)
    return None
