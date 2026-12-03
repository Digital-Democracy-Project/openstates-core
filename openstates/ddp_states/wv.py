"""
West Virginia's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

# ── Reader choice (OPEN-991; adds West Virginia's `application/pdf` and Word entries, which upstream does not have) ───


def readers():
    """West Virginia's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.common import extractor_for_element_by_xpath

    # The probe's gate C found two media types upstream's table does not list for `wv`: `application/pdf` and the Word
    # type (a .docx). scrapers/wv/bills.py (_scrape_versions_normally) lists a version's HTML, PDF and DOCX links as
    # separate links with the same version name, and the saved v126 probe documents (SB 1, v1 to v3) have all three
    # for every version. So the HTML page is the stored text (upstream's `text/html` reader, unchanged) and the PDF and
    # Word copies are not downloaded, as Texas's and Alaska's second copies are. NOT measured: whether any West
    # Virginia version has only a PDF or only a Word link (a larger saved sample is needed), and whether the HTML
    # reader keeps struck words or page furniture (OPEN-991 still lists that measurement).
    return {
        "text/html": extractor_for_element_by_xpath('.//*[@class="textcontainer"]'),
        "application/pdf": DoNotDownload,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DoNotDownload,
    }
