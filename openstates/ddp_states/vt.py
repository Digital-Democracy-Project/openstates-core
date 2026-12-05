"""
Vermont's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-1072; adds Vermont's `text/html` entry, which upstream does not have) ────────────────────────


def readers():
    """Vermont's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    # The probe's gate C (2026-10-31, 10 bills) found a `text/html` link that upstream's table does not list. Every
    # bill VERSION is a PDF (34 of 34). The only `text/html` links are DOCUMENT links, not bill text: "Witness List"
    # and "Committee Meetings" (10 each on the sample) and "Conference Committee Members" (the scraper adds it when a
    # bill has conferees; none on the sample). The archive reads a bill's versions only, never `bill.documents`, so no
    # such page is fetched whatever this says. The entry is there so gate C sees the media type as decided (as
    # Colorado's, South Dakota's and Ohio's are). The PDF entry is upstream's, unchanged.
    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": DoNotDownload}
