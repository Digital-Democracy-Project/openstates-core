"""
Alaska's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""


# ── Reader choice (OPEN-979) ─────────────────────────────────────────────────────────────────────────────────────────


def readers():
    """Alaska's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.ak import handle_alaska_html

    # OPEN-979: the BASIS text page is the source, read without margin numbers or bracketed deletions (see
    # fulltext/ak.py). Each version's PDF is not read ("application/pdf"); the scraper also
    # tags a bill's documents (sponsor statements, fiscal notes) with the bare type "pdf", which no text step reads.
    return {"text/html": handle_alaska_html, "application/pdf": DoNotDownload, "pdf": DoNotDownload}
