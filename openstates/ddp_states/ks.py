"""
Kansas's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Action labels (OPEN-1581) ────────────────────────────────────────────────────────────────────────────────────────

# The Senate's floor passage of a consent-calendar bill is the line "Consent Calendar Passed" (31 lines in 2025-2026,
# all in the `upper` organization, all stored with no label at all: Mac replica, 2026-12-11, 1,483 bills). The scraper's
# categorizer has no entry for it, so a Senate-origin bill passed that way had no Senate `passage`; the House's passage
# then read as the first and "Passed one chamber" never appeared (12 bills: SB 8, 9, 32, 92, 104, 125, 135, 146, 269,
# 366, 403, 473), and on 16 House-origin bills the Senate's consent passage, the second chamber's, was missed too.
# Anchored on the whole text: "Withdrawn from Consent Calendar and placed on General Orders" (7 lines) and the committee
# reports "... placed on Consent Calendar ..." (already `committee-passage-favorable`) are not passages.
_CONSENT_PASSED = re.compile(r"^\s*Consent Calendar Passed\s*$", re.IGNORECASE)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` added to the Senate's "Consent Calendar Passed", every other label as given."""
    labels = list(classification)
    if chamber == "upper" and _CONSENT_PASSED.match(description or "") and "passage" not in labels:
        labels.append("passage")
    return labels


# ── Reader choice (OPEN-975; adds Kansas's `text/html` entry, which upstream does not have) ──────────────────────────

# Every Kansas bill version carries two links: the PDF and `kslegislature.gov/<biennium>/documents/view-leg/?apn=<the
# PDF's path>`, the legislature's own viewer of the same paper as a web page. The probe (2026-10-31, gate C) failed on
# it: no `CONVERSION_FUNCTIONS['ks']['text/html']`. The page is the site's navigation, scripts and footer around one
# `<div class="document-html-body">`, and that holds the bill in one of two layouts. Read on 44 real pages (GET, 1 s
# apart, 2026-11-29; SB 1 to 10 with every version, HB 2002, 2010, 2050, HCR 5001, 5002, SCR 1601, 1602, and a
# committee report, a conference committee report and a floor amendment):
#
# * `leg-doc-wrap` (33 pages: introduced, committee-amended and some enrolled bills, resolutions, a conference committee
#   report): a header block of `<div class="leg-doc-header-line">` (for a printed bill: "As Amended by ...", the session,
#   the bill number, the sponsors and a page-range code like "1-3"), then one `<div class="leg-line">` per printed line
#   holding `<span class="leg-linenum">` (the margin number) and `<span class="leg-linecontent">` (the text). The margin
#   number is its own element, so it is left out by structure and never by a pattern on the text: a line that really
#   starts with a number ("15 U.S.C. § 260a") keeps it. The header lines are kept: for an enrolled bill (HB 2050 and SB 8,
#   the whole act, 21,469 and 3,050 characters) and for a conference committee report (15,258 characters) the header
#   block IS the document and the leg-lines are a few leftovers, so leaving it out would store a fraction of the paper.
#   Struck words are `<s>` ("a felony<s> which</s><em> that</em> prescribes"); they are taken out as Mississippi's and
#   Washington's readers do, so the text reads as the paper reads once amended (the PDF reader keeps them, as it keeps
#   struck words for every state it reads). Added words are `<em>` or `<u>` and stay.
# * `odt-generic-wrap` (11 pages: most enrolled bills and resolutions, committee reports, floor amendments): plain `<p>`
#   paragraphs, no margin numbers. Each paragraph is one line; empty ones (`&nbsp;`) are dropped.
#
# A page with neither is a layout this does not read: it raises, so the archive step fails loudly (as upstream's
# element helpers do) rather than store the page's navigation as the bill.
_BODY = '//div[@class="document-html-body"]'
_PRINTED = './/div[@class="leg-doc-header-line"] | .//div[@class="leg-line"]'  # in document order
_LINE_CONTENT = './*[@class="leg-linecontent"]'
_PARAGRAPH = './/p'


def _words_of(el: typing.Any) -> str:
    """The element's text without anything inside an `<s>`."""
    for struck in el.xpath(".//s"):
        struck.drop_tree()  # keeps the tail
    return el.text_content()


def _text_part(el: typing.Any) -> typing.Any:
    """A printed line's text element (without its margin number), or a header line itself."""
    if el.get("class") != "leg-line":
        return el
    content = el.xpath(_LINE_CONTENT)
    assert len(content) == 1, "a printed line without its text"
    return content[0]


def _lines(texts: typing.Iterable[str]) -> str:
    cleaned = (" ".join(text.replace("\xa0", " ").split()) for text in texts)
    return "\n".join(line for line in cleaned if line)


def readers():
    """Kansas's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from lxml import html

    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    def extract_ks_html(data: bytes, metadata: typing.Any) -> str:
        bodies = html.fromstring(data).xpath(_BODY)
        # As upstream's element helpers: fail if the page is not the one this reads.
        assert len(bodies) == 1, f"{len(bodies)} matches for {_BODY}"
        [body] = bodies
        printed = body.xpath(_PRINTED)
        if printed:
            return _lines(_words_of(_text_part(el)) for el in printed)
        paragraphs = body.xpath(_PARAGRAPH)
        assert paragraphs, "neither printed lines nor paragraphs in the document body"
        return _lines(_words_of(p) for p in paragraphs)

    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": extract_ks_html}
