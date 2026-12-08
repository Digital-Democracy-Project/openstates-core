"""
Delaware's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re
import typing

# ── Not-a-version papers (OPEN-1351) ─────────────────────────────────────────────────────────────────────────────────
# The scraper stores each floor amendment paper on a Delaware bill's page as a version of the bill, named after the
# amendment and the paper it amends: "HA 1 to HB 114", "SA 2 to SS 1 for SB 5", "HA 1 to HA 1 to HS 1 for HB 233" (an
# amendment to an amendment to a House substitute). 295 of the 1,594 Mac-replica Delaware versions (18.5%; the Stage 3
# gate's ceiling is 5.5%) are these, read on 2026-12-07 (all 296 distinct notes). Each is a line edit to the bill, not
# the bill. They are told apart from the 1,299 real versions, all noted "Bill Text", by their links alone: an amendment
# paper's link is a legis.delaware.gov Generate{Html,Pdf}Document URL with no `legislationName=`, a bill text's link
# names the bill (or is a GetPdfDocument attachment); the two groups do not overlap. The substitutes ("HS 1 for HB 1",
# "SS 1 for SB 1") are stored as "Bill Text" like any bill and stay versions. Whole-note shapes only.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A[HS]A \d+ to (?:[HS]A \d+ to )*(?:[HS]S \d+ for )?[HS](?:B|CR|JR|R) \d+\Z",
    re.IGNORECASE,
)


# ── Text reader for uploaded-attachment PDFs (OPEN-1408) ─────────────────────────────────────────────────────────────
# Upstream's `handle_delaware` reads a bill's HTML and returns "" for its PDF ("Delaware publishes all bills as both
# text and HTML"), which is stored as an extraction error. That holds for the generated papers (`GeneratePdfDocument`
# has a `GenerateHtmlDocument` twin: 1,277 of the 1,299 bill versions) but not for a bill the sponsors upload as a file:
# its only link is `GetPdfDocument?fileAttachmentId=N`, there is no HTML, and the empty read left the bill with no text
# (22 bills on the 2026-12-08 Mac replica, session 153: HB 46, 100, 101, 225, 226, 230, 270, 275, 500; HJR 5, 6, 7;
# SB 30, 50, 200, 225, 335, 336, 337; SJR 16, 17, 22). Read on 8 of them: real text-layer PDFs with margin line numbers,
# read in full by the numbered-lines reader. The rule is the link's shape, a class of documents, no bill named.
UPLOADED_ATTACHMENT_PDF = re.compile(r"/json/BillDetail/GetPdfDocument\?fileAttachmentId=\d+(?:&|\Z)", re.IGNORECASE)


def readers():
    """Delaware's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extract_line_numbered_pdf
    from openstates.fulltext.de import handle_delaware

    def extract_de_pdf(data: bytes, metadata: typing.Any) -> str:
        if UPLOADED_ATTACHMENT_PDF.search(metadata["url"]):
            return extract_line_numbered_pdf(data, metadata)
        return handle_delaware(data, metadata)

    return {
        "text/html": handle_delaware,
        "application/pdf": extract_de_pdf,
        "application/msword": DoNotDownload,
    }
