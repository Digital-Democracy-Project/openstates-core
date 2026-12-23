"""
Minnesota's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing


# ── An unofficial engrossment never ranks above an official one (OPEN-1807) ──────────────────────────────────────────
# "1st Unofficial Engrossment" is the revisor's own consolidated copy and carries the date of the official engrossment
# it sits beside ("1st Engrossment" 2025-04-01 and "1st Unofficial Engrossment" 2025-04-01 on SF 823; "2nd Engrossment"
# and "1st Unofficial Engrossment", 2026-05-13, on SF 3210). `note_stage` gives every engrossment (CHAMBER_PASSAGE, 0.0),
# so a pair with the same date tied and "latest" followed row order (Mac replica, 2026-12-23: 2 bills, the text of the
# two papers identical in both). The unofficial paper ranks one step below the official ones; the date, which comes
# first in the sort key, still decides every pair that has different dates.
_MN_UNOFFICIAL_ENGROSSMENT_RE = re.compile(r"\A\d+(?:st|nd|rd|th) Unofficial Engrossment\Z")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Minnesota's (stage, ordinal) for `version_ordering.version_sort_key` for an unofficial engrossment, or None to
    keep `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_CHAMBER_PASSAGE

    if _MN_UNOFFICIAL_ENGROSSMENT_RE.match(note.strip()):
        return (STAGE_CHAMBER_PASSAGE, -1.0)
    return None


def readers():
    """Minnesota's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.mn import handle_minnesota_html

    # OPEN-1646: the Senate resolution layout as well as the bill layout, see fulltext/mn.py.
    return {"text/html": handle_minnesota_html}
