"""
Texas's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-1128; adds Texas's `application/pdf` entry, which upstream does not have) ────────────────────


def readers():
    """Texas's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extractor_for_element_by_xpath

    # The probe's gate C found an `application/pdf` link that upstream's table does not list. scrapers/tx/bills.py adds an
    # HTML AND a PDF link for every bill version from the same version element (WebHTMLURL, WebPDFURL), and prod's read
    # of HB 1, HB 10 and HB 12 (8 versions) found every one with both and none PDF-only. So the HTML is the stored text
    # (upstream's `text/html` reader, unchanged: "aggressive, but the Washington & Texas HTML are both basically bare")
    # and the PDF second copy is not downloaded, as Alaska's and Connecticut's are.
    return {
        "text/html": extractor_for_element_by_xpath("//html"),
        "application/pdf": DoNotDownload,
    }
