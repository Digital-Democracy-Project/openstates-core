"""
West Virginia's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""
import re

# ── Not-a-version papers (OPEN-1348) ─────────────────────────────────────────────────────────────────────────────────
# The scraper (scrapers/wv/bills.py) stores two kinds of paper that are not bill texts as versions of the bill, and
# 531 of the 4,543 Mac-replica West Virginia versions (11.7%; the Stage 3 gate's ceiling is 5.5%) are these, read on
# 2026-12-07 (the saved text of both is empty on the replica; the papers themselves were read live, 3 GETs):
#   * the adopted amendment pages from `scrape_amendments`, named after the page's own file ("hb4004 s fin am _1 3-12
#     adopted.htm", "sb644 sfa rucker _amendment 1 2-26 adopted.htm", one "... adopted - copy.htm"; 507 stored, all from
#     /legisdocs/chamber/2026/RS/floor_amends/ or com_amends/). Each is one motion, "The Committee on Finance moved to amend
#     the bill on page 3, section 3, line 10, after the word "than" by striking out ... and inserting ...", or
#     "Delegate Phillips moved to amend the bill by striking out the title and substituting ...": a line edit, not the bill.
#   * the roll-call records of floor votes, "<what was moved> adopted (Roll No. 244)" (24 stored, 21 House and 3 Senate,
#     /legisdocs/2026/RS/votes/): the House's "RCS# 244" tally sheet, no bill text at all.
# The 4,012 others are the real versions and never end like this: "Introduced Version", "Committee Substitute",
# "Engrossed/Enrolled Committee Substitute", "... for the Committee Substitute", "Engrossed Version", "Enrolled Version",
# "Originating in Committee", and the resolutions' own "<type><n> sub<n>" (12). Whole-note shapes only.
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:.+adopted(?: - copy)?\.htm|.+\(Roll No\. \d+\))\Z", re.IGNORECASE
)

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
