"""
Colorado's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-1020; adds Colorado's `text/html` entry, which upstream does not have) ───────────────────────


def readers():
    """Colorado's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # The probe's gate C (2026-10-31, 10 bills) found a `text/html` link that upstream's table does not list. Every
    # bill VERSION is a PDF (69 of 69). The only `text/html` links are 36 committee-report DOCUMENT links (pages on
    # the legislature's S3 host). The archive reads a bill's versions only (`text_extract.archive_bill_versions` walks
    # `bill.versions` and `version.links`; `update_bill` takes the latest version's links), never `bill.documents`,
    # so no committee-report page is fetched or read whatever this says. The entry is there so gate C sees the media
    # type as decided, as South Dakota's `text/html` and Ohio's `application/pdf` are, and so a future change that
    # did walk documents would skip these pages rather than fail on them. The PDF entry is upstream's, unchanged.
    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": DoNotDownload}
