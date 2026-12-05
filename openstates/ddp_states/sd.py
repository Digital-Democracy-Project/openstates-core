"""
South Dakota's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re

# ── Not-a-version papers (OPEN-1261) ──────────────────────────────────────────────────────────────────────────────────
# The scraper stores each ADOPTED AMENDMENT's PDF as a bill version named by the amendment's own file name
# (scrapers/sd/bills.py, "Motion to amend": add_version_link with the amendment's Filename): a number and one letter for a
# bill ("218A", "133B", "1259B", "10A"), the measure's prefix first for a resolution ("HCR6011A", "HJR5001E", "SR701C").
# They are amendment papers, not versions of the bill, and `note_stage` cannot place them: 332 of the 1,554 Mac-replica
# South Dakota versions (21.4%; the Stage 3 gate's ceiling is 5.5%), 317 of the first shape and 15 of the second, read on
# 2026-12-03. The real versions are all placed by their own names and never look like this: "Introduced", "Enrolled" and
# "<committee> Engrossed" (all 1,222 others). Whole-name match only; nothing wider.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:(?:hcr|hjr|hr|scr|sjr|sr))?\d+[a-z]\Z", re.IGNORECASE
)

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
