"""
Colorado's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re

# ── Reader choice (OPEN-1043 struck-out law, OPEN-1020 adds Colorado's `text/html` entry) ─────────────────────────────

# OPEN-1043: Colorado's running page header, as the prod agent read it on saved HB 26-1116 PDFs ("PAGE 2-HOUSE BILL
# 26-1116", in versions 1 and 2). Whole lines only, so a sentence that mentions a page is never touched.
_PAGE_HEADER = re.compile(r"\s*PAGE \d+-[A-Z][A-Z .]*? \d{2}-\d{3,4}\s*")


def _without_page_headers(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if not _PAGE_HEADER.fullmatch(line))


def readers():
    """Colorado's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.al import read_without_struck_text
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # The probe's gate C (2026-10-31, 10 bills) found a `text/html` link that upstream's table does not list. Every
    # bill VERSION is a PDF (69 of 69). The only `text/html` links are 36 committee-report DOCUMENT links (pages on
    # the legislature's S3 host). The archive reads a bill's versions only (`text_extract.archive_bill_versions` walks
    # `bill.versions` and `version.links`; `update_bill` takes the latest version's links), never `bill.documents`,
    # so no committee-report page is fetched or read whatever this says. The entry is there so gate C sees the media
    # type as decided, as South Dakota's `text/html` and Ohio's `application/pdf` are, and so a future change that
    # did walk documents would skip these pages rather than fail on them.
    #
    # OPEN-1043: Colorado marks deleted law with a thin line drawn through the words (no font effect) and new law in
    # CAPITALS, which stay as they are. Alabama's reader (fulltext/al.py) takes the struck characters out; its strike
    # band (0.35 to 0.7 of the line height) holds the 0.42 the prod agent measured on saved HB 26-1116 v2 and v3, and
    # an underline-like rule at a word's foot (about 0.9) stays outside it. `extract_sometimes_numbered_pdf` drops the
    # margin line numbers of v3 and leaves an unnumbered v1/v2 alone; the running page header is dropped here. A
    # scanned version (v1, OCR text, no drawn lines) reads exactly as before, struck law and all: it cannot be found
    # from OCR text and is not guessed. The cover/summary page of a "includes all amendments" version is kept: it is
    # the legislature's own page, and nothing on it can be told from body text without reading real documents.
    read = read_without_struck_text(extract_sometimes_numbered_pdf)

    def read_colorado_pdf(data, metadata):
        return _without_page_headers(read(data, metadata))

    read_colorado_pdf.__wrapped__ = extract_sometimes_numbered_pdf  # type: ignore[attr-defined]
    return {"application/pdf": read_colorado_pdf, "text/html": DoNotDownload}
