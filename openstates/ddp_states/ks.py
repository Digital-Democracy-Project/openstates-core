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

# OPEN-1582: a vetoed Kansas bill is overridden by a two-thirds vote in each chamber. The Governor's veto goes back to the
# bill's own chamber ("Vetoed by Governor; Returned to House on ..."); each chamber then records "Motion to override veto
# prevailed; Yea 30, Nay 10" (a lost vote: "Motion to override veto failed; Veto sustained; Yea 81, Nay 42, Absent 2"),
# and nothing after the second chamber's line says the bill is law. All 70 such lines in 2025-2026 (Mac replica,
# 2026-12-11, 1,483 bills: 69 prevailed in 35 bills, 1 failed) were stored with no label, so ddp-broker-py `bill_stage`,
# which leaves Vetoed only for a later signature or `became-law`, read SB 269 and the other 34 overridden bills as
# Vetoed. Labels, as Oklahoma's and North Carolina's overrides: `veto-override-passage` / `veto-override-failure` (the
# reader makes no entry for the first and Failed for the second), and `became-law` on the prevailed override of the
# chamber the bill did not come from (the second override completes it). Anchored on the whole opening: the line-item
# lines ("Motion to override line item veto prevailed; Line item veto 26(a) ... overridden", 23 lines, labelled
# `executive-veto-line-item`) never match, and "No motion to reconsider vetoed bill; Veto sustained" is not a motion.
_OVERRIDE_PREVAILED = re.compile(r"^\s*Motion to override veto prevailed\b", re.IGNORECASE)
_OVERRIDE_FAILED = re.compile(r"^\s*Motion to override veto failed\b", re.IGNORECASE)
_ORIGIN_CHAMBER = {"H": "lower", "S": "upper"}


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: `passage` added to the Senate's "Consent Calendar Passed", `veto-override-passage` or
    `veto-override-failure` to a whole-bill veto override motion, every other label as given."""
    labels = list(classification)
    if chamber == "upper" and _CONSENT_PASSED.match(description or "") and "passage" not in labels:
        labels.append("passage")
    if _OVERRIDE_PREVAILED.match(description or "") and "veto-override-passage" not in labels:
        labels.append("veto-override-passage")
    if _OVERRIDE_FAILED.match(description or "") and "veto-override-failure" not in labels:
        labels.append("veto-override-failure")
    return labels


def classify_bill_action(
    *,
    identifier: typing.Optional[str],
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels given its bill: the prevailed veto override of the chamber the bill did not come from is
    `became-law` as well (the second override completes it). Every other action keeps its labels."""
    labels = list(classification)
    origin = _ORIGIN_CHAMBER.get((identifier or "").strip()[:1].upper())
    if (
        origin
        and chamber in ("lower", "upper")
        and chamber != origin
        and _OVERRIDE_PREVAILED.match(description or "")
        and "became-law" not in labels
    ):
        labels.append("became-law")
    return labels


# ── Version rules (OPEN-1617) ───────────────────────────────────────────────────────────────────────────────────────

# Kansas's versions carry no date, so every amended text tied at (amendment, 0) in `version_sort_key` and came out in name
# order: "As Amended by House Committee" before "As Amended by Senate Committee" before "{... of the Whole}" whatever
# the bill's history (HB 2522, a House bill, was served As Introduced, Senate Committee, {House Committee of the Whole},
# House Committee; its dated actions say House committee report 2026-02-12, House Committee of the Whole 2026-02-18,
# Senate committee report 2026-03-16). The legislature's order is the same on every bill: the chamber the bill came from
# first (its committee report, its Committee of the Whole, an amendment on final action), then the other chamber's (its
# committee, its Committee of the Whole, final action), then Enrolled. The name says the chamber and the step; the bill's
# own chamber (`origin`, from its identifier) says which comes first. "As Further Amended by ..." is a later committee
# report of the same chamber and follows the chamber's plain committee text. Checked against the dated actions of all 1,483
# bills of 2025-2026 (Mac replica, 2026-12-12): of 192 bills with two or more amended texts whose actions could be matched
# (a committee report, a Committee of the Whole or a final action by chamber), this order agrees on 192; name order on 110.
_AMENDED_NAME = re.compile(
    r"\A\{?as (?P<further>further )?amended by (?P<chamber>house|senate)"
    r"(?P<step> committee of the whole| on final action| committee(?: on .+)?)\}?\Z",
    re.IGNORECASE,
)
_STEPS = {"committee of the whole": 3, "on final action": 4}  # a committee text, plain or "on X", is step 1


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Kansas's (stage, ordinal) for `version_ordering.version_sort_key`, given the version's note and the bill's origin
    chamber ("house" / "senate"), or None to keep `note_stage`'s. See the block comment above."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_CHAMBER_PASSAGE

    m = _AMENDED_NAME.match(note.strip())
    if not m or origin not in ("house", "senate"):
        return None
    step = _STEPS.get(m.group("step").strip().lower(), 2 if m.group("further") else 1)
    if m.group("chamber").lower() == origin:
        return (STAGE_AMENDMENT, float(step))
    return (STAGE_CHAMBER_PASSAGE, 0.1 * step)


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
