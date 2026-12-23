"""
Wisconsin's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Amendment papers are not bill versions (OPEN-1450) ────────────────────────────────────────────────────────────────
#
# Wisconsin's plain "Senate Amendment N" / "Assembly Amendment N" papers are not bill texts: each is a short list of
# line edits that opens, after the one header line ("- 2026 LEGISLATURE   LRBa0821/1"), "At the locations indicated,
# amend the bill as follows:" (also "amend the resolution", "amend the amendment", "amend the substitute
# amendment"), 630 to 740 characters at the median. Measured 2026-12-09 on the Mac replica
# (openstates_rds_repl_20260911), over all 3,366 stored Wisconsin documents: 310 open this way (172 Senate, 138
# Assembly) and every one was stored as a bill version and compared with the previous version, so 310 of the state's
# 557 comparisons were an edit list against a whole bill. The papers are told by their text, as for Georgia's SFA
# papers (OPEN-959) and Illinois's (OPEN-1139). The target is "the bill" (279 of the 310, a few wrapped as "the
# bill, as shown by Assembly Substitute Amendment 1"), "the substitute amendment" (24) or "the amendment" (7); "the
# resolution" is not on the replica's text (the ticket names it) and is kept for the same papers on a resolution.
# The 3,056 other documents stay versions: "Bill Text", "Text as Enrolled", resolutions, and the Assembly / Senate
# Substitute Amendments (about 150), which are full replacement texts opening with the bill's own "AN ACT ..." /
# "Relating to: ..." lines. Core's `is_amendment_text` (OPEN-564) also never flags a text holding "be it enacted" /
# "be it resolved".
AMENDMENT_TEXT_OPENING = re.compile(
    r"\A(?:[^\n]*\n){0,2}?[ \t]*At\s+the\s+locations\s+indicated,\s+amend\s+the\s+"
    r"(?:bill|resolution|amendment|substitute\s+amendment)\b",
    re.IGNORECASE,
)

# ── Which chamber's substitute amendment is later (OPEN-1806) ─────────────────────────────────────────────────────────
#
# "Senate Substitute Amendment 1" and "Assembly Substitute Amendment 1" of one bill are the same stage and ordinal (1.0),
# so SB 248 (the one bill on the Mac replica, 2026-12-23, whose top was this tie) kept the database's row order. A
# substitute amendment is a whole replacement text; the chamber the bill started in writes its own first and the other
# chamber's follows (the drafting numbers on SB 248, LRBs0119 then LRBs0463, agree). Same stage; the other chamber's
# paper takes the half step after the origin chamber's of the same number. Only Senate bills can be read: core's
# `origin_chamber` knows "H" and "S" prefixes, not Wisconsin's "AB"/"AJR", so an Assembly bill's origin is None and keeps
# `note_stage`'s answer (on the Mac replica, 2026-12-23, the four bills holding both chambers' substitute amendments, SB 7,
# SB 248, SB 277 and SB 622, are all Senate bills).
_SUBSTITUTE_RE = re.compile(r"(Senate|Assembly) Substitute Amendment (\d+)")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Wisconsin's (stage, ordinal) for `version_ordering.version_sort_key`, given the version's note and the bill's
    origin chamber ("house" / "senate"), or None to keep `note_stage`'s. See the block comment above."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    m = _SUBSTITUTE_RE.fullmatch(note)
    if m is None or origin != "senate":
        return None
    return (STAGE_AMENDMENT, float(m.group(2)) + (0.0 if m.group(1) == "Senate" else 0.5))
