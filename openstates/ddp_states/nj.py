"""
New Jersey's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import datetime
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


# ── A substitute's reprint after the substitute (OPEN-1809) ───────────────────────────────────────────────────────────
# New Jersey stores a committee's substitute ("Assembly Committee Substitute ATU 6/4/26 ACS", file `3980_U1.HTM`) and each
# reprint of it ("Reprint of Substitute AST 12/10/26 1R ACS", file `3980_R1.HTM`) as separate versions with no stored date.
# `note_stage` gives all of them (AMENDMENT, 0.0), so 31 bills (Mac replica, 2026-12-23: 20 pairs, 8 triples, 3 quads of
# these papers) tied on the whole sort key and "latest" followed the database's row order. The later paper is the one
# with the later date in its own note, then the higher reprint number; that is also the order of the file family
# `_U1`, `_U2`, then `_R1`, `_R2` (31 of 31 agree). The date and the number become a small ordinal below 1, so a
# substitute family sorts among itself by date and stays ahead of the plain "Reprint <committee> <date> <N>R" papers
# (ordinal N, 1 and up), which `version_note_stage` above gives, as it did with ordinal 0.0. A name with no date keeps
# `note_stage`'s ordinal.
_SUBSTITUTE_FAMILY = re.compile(
    r"(?:(?:Assembly|Senate) Committee Substitute|Reprint of Substitute)(?: [A-Za-z]+)? ([0-9]{1,2})/([0-9]{1,2})/([0-9]{2})"
    r"(?: ([1-9][0-9]*)R)?(?: .*)?"
)
_DAY_ORIGIN = datetime.date(2000, 1, 1)


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """New Jersey's (stage, ordinal) for `version_ordering.version_sort_key` for a committee substitute or a reprint of
    a substitute, or None to keep `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    match = _SUBSTITUTE_FAMILY.fullmatch(note.strip())
    if match is None:
        return None
    month, day, year, reprint = match.groups()
    try:
        days = (datetime.date(2000 + int(year), int(month), int(day)) - _DAY_ORIGIN).days
    except ValueError:
        return None
    # days since 2000 stay below 100,000 until the year 2273, so the date fills [0, 1) in steps of 1e-5; the reprint
    # number takes the part of a step below that, as a bounded rising offset n/(n+1) of 0.9e-5 (a reprint with no
    # number counts as n = 0.5; a substitute itself none: before its reprints), so no reprint number, however large,
    # reaches the next day
    if not note.strip().startswith("Reprint"):
        return (STAGE_AMENDMENT, days * 1e-5)
    n = int(reprint) if reprint else 0.5
    return (STAGE_AMENDMENT, days * 1e-5 + 0.9e-5 * n / (n + 1))
