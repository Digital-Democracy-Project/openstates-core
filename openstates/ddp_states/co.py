"""
Colorado's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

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


# ── Scanned PDFs (OPEN-1642) ──────────────────────────────────────────────────────────────────────────────────────────

# All 273 stored "Signed Act" PDFs that read as empty text are copier scans with no text layer at all (Xerox AltaLink;
# 2,484 pages, 3 to 70 per file), measured on the Mac replica and the saved files 2026-12-12. With this on, the text step
# reads such a PDF with Tesseract (`fulltext/ocr.py`) when the normal reader finds next to nothing for its page count,
# stores the text with `ocr_applied` set and gives it no comparison. A Colorado PDF with a text layer never reaches OCR.
OCR_IMAGE_ONLY_PDF = True


# ── Version names (OPEN-1560) ─────────────────────────────────────────────────────────────────────────────────────────

# Colorado's scraper names each version after the legislature's own label. On the Mac replica (2026-12-11) the 3,712
# stored versions were: Introduced 708, Engrossed 555, Reengrossed 475 and "Engrossed (2)" 3 (core's own rules stage
# these), and Revised 502, Rerevised 446, Final Act 442, Signed Act 512, Resolution/Memorial 69 (no stage: 1,971, 53.1%
# against the 5.5% gate). Versions have no dates, but each link is `bill_files/<N>/download` and N rises with time; over
# every pair of notes on one bill the order is Introduced, Engrossed, Reengrossed, Revised, Rerevised, Final Act, Signed
# Act (Rerevised before Revised in 1 of 446 pairs), and Resolution/Memorial after Engrossed and Revised and before
# Signed Act (68 of 69). So Revised and Rerevised are the second chamber's amended texts, printed AFTER the first
# chamber's Engrossed and Reengrossed (chamber passage, ordinal 0 whatever the "(N)"): the amendment stage would sort
# them before those and make the comparisons run backwards, so they take the chamber-passage stage with ordinals 1 and
# 2, the first and second amended text after the first chamber's passage. Final Act is the act as passed (final
# passage), Resolution/Memorial a resolution's adopted text (a bill with a Final Act has none: final passage too),
# Signed Act the governor's signature (enacted). Exact names only; anything else stays as `note_stage` gives it.


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """Colorado's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_CHAMBER_PASSAGE, STAGE_ENACTED, STAGE_FINAL_PASSAGE

    return {
        "Revised": (STAGE_CHAMBER_PASSAGE, 1.0),
        "Rerevised": (STAGE_CHAMBER_PASSAGE, 2.0),
        "Final Act": (STAGE_FINAL_PASSAGE, 0.0),
        "Resolution/Memorial": (STAGE_FINAL_PASSAGE, 0.0),
        "Signed Act": (STAGE_ENACTED, 0.0),
    }.get(note)
