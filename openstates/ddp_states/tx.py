"""
Texas's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import typing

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


# ── Version order (OPEN-1354) ────────────────────────────────────────────────────────────────────────────────────────

# Texas's committee reports are named for their chamber ("House Committee Report", "Senate Committee Report"), and the
# order of a bill's texts depends on whether that chamber is the bill's own: the origin chamber's committee reports the
# bill, then the chamber passes it ("Engrossed"), then the second chamber's committee reports it, then "Enrolled".
# note_stage's "report" rule gives both reports chamber passage + 0.25, after "Engrossed" (0), which is right only for
# the second chamber's: the origin chamber's reports (22 House and 15 Senate where the bill also has an Engrossed text,
# OPEN-1024 measurement, Mac replica, 2026-12-07) were ordered after the Engrossed text they precede.
# So the origin chamber's report is an amendment-stage text (the stage
# before chamber passage), as Oklahoma's committee texts in their own chamber (ok.py); the second chamber's keeps note_stage's rank. Exact names: the only two Texas notes naming a committee (every distinct Texas note on the replica:
# Introduced, Enrolled, Engrossed, House Committee Report, Senate Committee Report).
_COMMITTEE_REPORT_CHAMBER = {"house committee report": "house", "senate committee report": "senate"}


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Texas's (stage, ordinal) for `version_ordering.version_sort_key`, given the version's note and the bill's origin
    chamber ("house" / "senate"), or None to keep `note_stage`'s. See the block comment above."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    if origin is not None and _COMMITTEE_REPORT_CHAMBER.get(note.lower()) == origin:
        return (STAGE_AMENDMENT, 0.0)
    return None
