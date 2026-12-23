"""
Florida's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── Proposed committee bill before the filed bill (OPEN-1807) ────────────────────────────────────────────────────────
# A Senate committee bill is stored twice, "S 7014 pb" (the proposed committee bill) and "S 7014 Filed" (the same bill
# once it was filed, the bill as introduced). `note_stage` gives both (INTRODUCED, 0.0), no date, so all 60 bills that
# hold the pair tied on every part of the sort key and "latest" followed the database's row order (Mac replica,
# 2026-12-23: 60 Senate bills, 7xxx and 2xxx committee bills and SCR 70xx; 45 of the 60 pairs hold the same text).
# The proposed bill comes first, so it ranks one step below the filed one. Every other note returns None, and the match
# is the whole shape all 151 stored "pb" notes have ("S 7014 pb", "S 2516E pb": chamber letter, number, "pb").
_FL_PROPOSED_BILL_RE = re.compile(r"\A[HS] \d+[A-Z]? pb\Z")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Florida's (stage, ordinal) for `version_ordering.version_sort_key` for a "<bill> pb" note, or None to keep
    `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_INTRODUCED

    if _FL_PROPOSED_BILL_RE.match(note.strip()):
        return (STAGE_INTRODUCED, -1.0)
    return None


# ── Reader choice (OPEN-1495) ────────────────────────────────────────────────────────────────────────────────────────
# Florida's `text/html` paper has two layouts. Every 2023 to 2026 paper (and Senate bills 12 to 44 of 2027) is one `<pre>`
# block of numbered lines, which upstream's `extract_pre_tag_html` reads. From Senate bill 46 of 2027 the Senate site
# serves a page its converter (Aspose.Words) draws: no `<pre>`; every printed line is a few absolutely placed
# `<span class="awspan ...">` inside `<div class="awdiv">` boxes, nested so a span's position is the sum of its
# ancestors' `left` and `top`, one `<div class="awpage">` per page. The archive stored an empty `is_error` row for each
# (12 in the 2027-12-09 run, "0 matches for .//pre"). This reads that layout by position: the spans of one page at the
# same height are one printed line, left to right (a margin line number is its own span at the left; the text spans
# follow). Then the same rule as the `<pre>` reader applies: a line is kept only when it starts with its margin number,
# and the number is dropped, so the page header ("Florida Senate - 2027 SB 46"), the drafting code line, the "Page n of
# m" footer and the "CODING: Words stricken ..." note fall out by the same rule as in the PDF reader. Struck and added
# words both stay, as in the PDF reader. A page with neither layout raises, so the archive fails loudly as before, and
# so does a span page that yields no text (no silent empty row).
_AW_PAGE = "awpage"
_AW_SPAN = "awspan"
_STYLE_OFFSET_RE = re.compile(r"(?<![\w-])(left|top):\s*(-?[\d.]+)pt")


def _classes(el: typing.Any) -> typing.List[str]:
    return (el.get("class") or "").split()


def _offsets(el: typing.Any) -> typing.Tuple[float, float]:
    found = {k: float(v) for k, v in _STYLE_OFFSET_RE.findall(el.get("style") or "")}
    return found.get("left", 0.0), found.get("top", 0.0)


def _aspose_lines(root: typing.Any) -> typing.List[str]:
    """The printed lines of an Aspose-drawn page: (page, height) groups of spans, each joined left to right."""
    rows: typing.Dict[typing.Tuple[int, float], typing.List[typing.Tuple[float, str]]] = {}
    order: typing.List[typing.Tuple[int, float]] = []

    def walk(el: typing.Any, page: int, x: float, y: float) -> None:
        for child in el:
            if not isinstance(child.tag, str):
                continue
            dx, dy = _offsets(child)
            if _AW_SPAN in _classes(child):
                key = (page, round(y + dy, 1))
                if key not in rows:
                    rows[key] = []
                    order.append(key)
                rows[key].append((x + dx, child.text_content()))
            else:
                walk(child, page, x + dx, y + dy)

    pages = [el for el in root.iter("div") if _AW_PAGE in _classes(el)]
    for number, page_el in enumerate(pages):
        walk(page_el, number, 0.0, 0.0)
    lines = []
    for key in sorted(order):
        texts = [t.replace("\xa0", " ") for _, t in sorted(rows[key], key=lambda span: span[0])]
        # the margin number is its own span: keep one space between it and the words, as the <pre> layout has
        lines.append(texts[0] + " " + "".join(texts[1:]).rstrip() if texts[0].strip().isdigit() else "".join(texts).rstrip())
    return lines


def readers():
    """Florida's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from lxml import html

    from openstates.fulltext.common import extract_line_numbered_pdf, extract_pre_tag_html
    from openstates.fulltext.utils import text_after_line_numbers

    def extract_fl_html(data: bytes, metadata: typing.Any) -> str:
        root = html.fromstring(data)
        if root.findall(".//pre"):
            return extract_pre_tag_html(data, metadata)  # the old layout, unchanged (and its own failure if not one)
        if not any(_AW_SPAN in _classes(el) for el in root.iter("span")):
            return extract_pre_tag_html(data, metadata)  # neither layout: raises "0 matches for .//pre", as before
        text = text_after_line_numbers("\n".join(_aspose_lines(root)))
        if not text.strip():  # an explicit raise, not an assert: it must hold under python -O too
            raise ValueError("an Aspose-drawn page with no numbered lines")
        return text

    return {"text/html": extract_fl_html, "application/pdf": extract_line_numbered_pdf}


# ── Pre-diff text cleaning (OPEN-1378) ───────────────────────────────────────────────────────────────────────────────
# Read on every stored Florida comparison on the Mac replica (8,265 not empty, 1,553,311 changed lines, 2026-12-07):
# 7.2% of the changed lines were noise, and 505 comparisons (6.1%) were 95% or more noise, 503 of them PDF.
#   * spacing: 107,356 lines (96,267 in PDFs) were the same words on the other side with other spaces. The PDF reader
#     keeps the page's layout, so "Section 1.       Section 775.21" has a different run of spaces from one print
#     to the next (and an em space between a section number and its text).
#   * "A bill to be entitled": 1,618 comparisons. The Enrolled PDF has no such line; every earlier print does.
#   * a bare bill number line ("HB 5001E", the appropriations bill's page heading): 500 lines, all in one special
#     session's budget bill.
#   * blank lines: 1,942.
# Every line is cut to its words joined by one space (any run of spaces, tabs or em spaces), blank lines go, and the
# two bare lines go. Nothing is re-wrapped and no other line is touched, so a changed word still shows. Both sides are
# cleaned alike, whatever the media type.
_FL_TITLE_LINE = "A bill to be entitled"
_FL_BARE_BILL_NUMBER_RE = re.compile(r"(?:HB|SB|HJR|SJR|HCR|SCR|HR|SR|HM|SM) \d+[A-Z]?")


def _clean_fl_text(text: str) -> str:
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return "\n".join(
        line for line in lines if line and line != _FL_TITLE_LINE and not _FL_BARE_BILL_NUMBER_RE.fullmatch(line)
    )


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Florida's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_fl_text(prior_text), _clean_fl_text(raw_text)


# ── Action labels (OPEN-1076) ────────────────────────────────────────────────────────────────────────────────────────
# A Senate bill the House companion replaces gets one action line "Substituted HB 385 (Vetoed by Governor)": the House
# bill's own fate copied onto the Senate bill's line. The scraper tags it `executive-veto`, so the Senate bill, which
# was laid on the table and never reached the governor, read as Vetoed (stage Vetoed, stopped_in executive).
# Read on the Mac replica (2026-12-18, all 117,046 stored Florida actions): 20 Senate bills (2023 to 2026) carry the
# label only through such a line; every one of the 62 `executive-veto` lines is either one of these 20 or starts
# "Vetoed by Governor" (42, the bill's own veto). Of the 1,374 lines that start "Substituted", the other 1,354 carry no
# label. The fix is the line's shape: a line that starts "Substituted" reports a substitution, so no governor action
# named in it is this bill's.
_SUBSTITUTED_LINE_RE = re.compile(r"\s*Substituted\b")

# A bill the governor lets lapse into law gets "Allowed to become Law without Governor's Signature" (then "Chapter No."),
# stored with no label, so the stage rule stopped at Sent to governor (HB 1219, HB 6503, HB 677 of 2025: 3 stored lines,
# all 3 with no label, Mac replica 2026-12-18). Florida's signed bills carry `executive-signature` on "Approved by
# Governor"; this line takes `became-law`, the label the stage rule reads as Signed into law and Montana, Kansas and
# Oklahoma already use for a law without the governor's signature.
_ALLOWED_TO_BECOME_LAW_RE = re.compile(r"\s*Allowed to become Law without Governor['\u2019]s Signature\b", re.I)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: a line that starts "Substituted" drops the `executive-*` labels (the governor action in its
    parenthesis is the companion bill's); "Allowed to become Law without Governor's Signature" gains `became-law`;
    every other line keeps its labels as given."""
    labels = list(classification)
    if _SUBSTITUTED_LINE_RE.match(description or ""):
        labels = [c for c in labels if not c.startswith("executive-")]
    elif _ALLOWED_TO_BECOME_LAW_RE.match(description or "") and "became-law" not in labels:
        labels.append("became-law")
    return labels
