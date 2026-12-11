"""
New Hampshire's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import typing

# ── Version names (OPEN-1573) ─────────────────────────────────────────────────────────────────────────────────────────

# The New Hampshire scraper names each version after the General Court's own label. On the Mac replica (2026-12-11) the
# 2,343 stored versions were: Introduced 1,155, CHAPTERED FINAL VERSION 300, As Amended by the House 284, As Amended by
# the Senate 260, "(2nd)" variants of the last two 14 and 10 (core's own rules stage all of these), and "Version adopted
# by both bodies" 320 (no stage: 13.7% against the 5.5% gate). Versions have no dates, but each link is
# `pdf.aspx?id=<N>&q=billVersion` and N rises with time; on every bill that has one, "Version adopted by both bodies"
# comes after the Introduced version (320 of 320), after every As Amended by the House / Senate text (181 + 169 + 7 + 6
# pairs, none the other way) and before the CHAPTERED FINAL VERSION (300 of 300). It is the text both chambers have
# adopted, after the last amendment and before the act is chaptered: final passage, as Colorado's "Final Act" and
# Vermont's "As Adopted" are; the enacted stage stays with the chaptered version. Exact name only; anything else stays
# as `note_stage` gives it.


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New Hampshire's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_FINAL_PASSAGE

    return (STAGE_FINAL_PASSAGE, 0.0) if note == "Version adopted by both bodies" else None
