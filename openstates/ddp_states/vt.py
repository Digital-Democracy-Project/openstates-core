"""
Vermont's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re

# ── Not a bill version (OPEN-1491) ────────────────────────────────────────────────────────────────────────────────────

# "Act Summary" (ACT<N> Act Summary.pdf, one beside each "As Enacted"; 191 on the Mac replica, 2026-12-10): the Office
# of Legislative Counsel's summary of the act ("This act summary is provided for the convenience of the public ... It
# is not intended to aid in the interpretation of legislation"; read for H.2 / Act 4), not the bill's text, so it takes
# no diff and is no baseline for the next version. The scraper leaves "Opens in a new window" on the end of every note
# (see note_stage()'s Vermont block), so the pattern allows it. Its stage (just after "As Enacted") is note_stage's.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(r"\Aact summary(?:opens in a new window)?\Z", re.IGNORECASE)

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
