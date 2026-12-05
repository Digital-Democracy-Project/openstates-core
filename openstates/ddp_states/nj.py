"""
New Jersey's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-1171; adds New Jersey's `application/pdf` entry, which upstream does not have) ──────────────


def readers():
    """New Jersey's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extractor_for_element_by_xpath

    # The probe's gate C found an `application/pdf` link that upstream's table does not list. scrapers/nj/bills.py adds an
    # HTML AND a PDF link for every bill version from the same document record (BILLWP row: .HTM and .PDF), so no version
    # is PDF-only. The HTML is the stored text (upstream's `text/html` reader, unchanged) and the PDF second copy is not
    # downloaded, as Texas's (OPEN-1128), Alaska's and Connecticut's are.
    return {
        "text/html": extractor_for_element_by_xpath('.//*[@class="WordSection3"]'),
        "application/pdf": DoNotDownload,
    }
