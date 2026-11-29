"""
South Dakota's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-988; adds South Dakota's `application/pdf` entry, which upstream does not have) ───────────────


def readers():
    """South Dakota's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.sd import handle_south_dakota_pdf

    # The PDF is the text (see fulltext/sd.py). The `text/html` link on a bill's first version is the legislature's
    # script-driven viewer page: read on 2026-11-29 it holds no bill text and none of the "fullContent" element
    # upstream's entry looks for, so it is not downloaded rather than failing the archive step on every first version.
    return {"application/pdf": handle_south_dakota_pdf, "text/html": DoNotDownload}
