"""
New Jersey's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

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


# ── Version names (OPEN-1535) ─────────────────────────────────────────────────────────────────────────────────────────

# New Jersey's scraper names a committee's or a house's reprint of a bill "Reprint <committee or house> <date> <N>R":
# "Reprint SBA 6/28/26 1R" (Senate Budget and Appropriations), "Reprint ABU 6/28/26 2R", "Reprint Senate 5/28/26 2R",
# "Reprint Assembly 9/24/26 2R"; N counts the reprints (1R, 2R, 3R, 4R). All 625 of New Jersey's 12,417 versions with no
# stage (5.03% against the 5.5% gate, Mac replica 2026-12-10) are of this family: 496 "Reprint <committee> <date> 1R", 63
# "2R", 10 "3R", the Senate's and the Assembly's own reprints, and a few without a committee or an R number. A reprint is
# the bill reprinted with the amendments adopted so far, the amendment stage, ordered by N, as Nevada's "Reprint <N>"
# (OPEN-849). Exact shape only: "Reprint", at most one committee or house word, a date, "<N>R". The substitutes
# ("Reprint of Substitute SBA 6/24/26 1R SCS S2566", "Senate Committee Substitute SCM 3/16/26 SCS S1197") already have
# their stage from core's own rules and do not match. Anything else stays as `note_stage` gives it.
_REPRINT = re.compile(r"Reprint(?: [A-Za-z]+)? [0-9]{1,2}/[0-9]{1,2}/[0-9]{2} ([1-9][0-9]*)R")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New Jersey's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    match = _REPRINT.fullmatch(note)
    if match is None:
        return None
    return (STAGE_AMENDMENT, float(match.group(1)))
