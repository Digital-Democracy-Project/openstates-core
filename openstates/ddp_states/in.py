"""
Indiana's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Action labels (OPEN-1672) ─────────────────────────────────────────────────────────────────────────────────────────

# The scraper's categorizer (scrapers/in/actions.py) tags `failure` on any line with "failed" in it that no earlier rule
# claims, and an amendment line gets both `amendment-failure` and `failure`. The alert engine's stage reading takes
# `failure` as the bill failing, so a lost floor amendment or a lost motion made a bill read "Failed" and then move
# on to passed and signed (47 bills, 60 stage entries; `validate_bill_stages --jurisdictions in`, Mac replica,
# 2026-12-13). Indiana's 200 failure-tagged lines (Mac replica, 2026-12-13) are:
#
# * 195 "Amendment #N (<member>) failed; ..." lines (roll call, voice vote, division): a lost amendment, not the bill.
#   `amendment-failure` stays.
# * 3 SB 76 lines "Recommitted to Committee on ... pursuant to House Rule 126.4 [; ]failed[; ]": the motion to recommit
#   lost, so the bill stays where it was.
# * 1 HB 1032 "Motion to postpone indefinitely, failed Roll Call N": the motion to kill the bill lost, so the bill
#   lives (it passed the House the same day and was later defeated on Senate third reading).
# * 1 HB 1119 "Third reading: failed for lack of constitutional majority": the bill's own defeat. Stays `failure`.
#
# The same bills' real defeats, "Third reading: defeated; Roll Call N" (HB 1032 and HB 1122, Senate), carry no
# `failure` at all (the categorizer's rule is for "failed"), so the first of them read Failed only through its lost
# motion to postpone. A third reading that is defeated is the bill failing, so it gets `failure`.
_NOT_THE_BILL_FAILING = re.compile(r"^(Amendment\b|Recommitted to Committee\b|Motion to postpone indefinitely\b)", re.I)
_THIRD_READING_DEFEATED = re.compile(r"^Third reading: defeated\b", re.I)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `failure` on a lost amendment, a lost motion to recommit or a lost motion to postpone
    indefinitely (they are not the bill failing); `failure` on a defeated third reading; every other label as given."""
    text = (description or "").strip()
    labels = list(classification)
    if _NOT_THE_BILL_FAILING.match(text):
        labels = [c for c in labels if c != "failure"]
    elif _THIRD_READING_DEFEATED.match(text) and "failure" not in labels:
        labels.append("failure")
    return labels


# ── Version names (OPEN-1514) ─────────────────────────────────────────────────────────────────────────────────────────

# Indiana's scraper stores the legislature's own stage name for each printing (scrapers/in/bills.py, `stageVerbose`):
# "Introduced <type>", "Engrossed <type>" and "Enrolled <type>" say their stage, and core reads those already. A
# committee's reported text is stored under the plain "<House|Senate> <Bill|Resolution> (<H|S>)", with no stage word:
# 405 of Indiana's 1,654 versions (24.5%, over the Stage 3 ceiling of 5.5%) had no stage (Mac replica, 2026-12-10):
# Senate Bill (S) 103, House Bill (S) 103, House Bill (H) 92, Senate Bill (H) 84, House Resolution (H) 6, House
# Resolution (S) 6, Senate Resolution (S) 6, Senate Resolution (H) 5. The link of each is the committee-report print
# (HB 1001: "House Bill (H)" is HB1001.02.COMH.pdf, between 01.INTR and the engrossed print; "House Bill (S)" is
# 04.COMS.pdf; SB 1: "Senate Bill (H)" is 03.COMH.pdf), the bill as a committee reported it with its amendments: an
# amendment-stage text, as Alaska's committee substitutes. All 405 are on bills that also have an "Introduced" version.
# Core reads them as that stage for Indiana only (`version_ordering.version_stage`, as for Tennessee's CURRENT_TEXT_NOTES),
# by the exact stored name.
AMENDMENT_STAGE_NOTES = frozenset(
    {
        "House Bill (H)",
        "House Bill (S)",
        "Senate Bill (H)",
        "Senate Bill (S)",
        "House Resolution (H)",
        "House Resolution (S)",
        "Senate Resolution (H)",
        "Senate Resolution (S)",
    }
)

# ── Version order (OPEN-1673) ─────────────────────────────────────────────────────────────────────────────────────────

# Indiana's versions carry no date and their names do not place them in time: the same name stands for the House's
# and the Senate's committee reports ("House Bill (H)" and "House Bill (S)" both rank as amendment texts) and the
# engrossed prints of the two chambers ("Engrossed House Bill (H)", "Engrossed House Bill (S)") rank alike, so the
# pair tied on every sort key and came out in the order the rows arrived in. Worse, the second chamber's committee
# report ranked as amendment stage, before the first chamber's engrossed print (HB 1348: 03.ENGH, then 04.COMS).
# Research Questions' measurement on the 935 bills of the 124th General Assembly (govbot copy plus the Mac replica's
# 1,654 versions, 2026-12-13): of 262 bills with two or more versions, 144 had two versions with the same sort key
# and 42 were wrong by rank whatever the input order. The legislature numbers every print in its file name
# (HB1348.01.INTR, .02.COMH, .03.ENGH, .04.COMS, .05.COMS, .06.ENGS, .07.ENRS) in the order it published them, so the
# print number orders the versions, as Georgia's document number does (OPEN-602). A version can hold two prints
# (SB 76 "Engrossed Senate Bill (S)": 04.ENGS and 07.ENGH); the text it stands for is the last file by URL
# (OPEN-578), so the largest number is its place (`version_ordering.document_number`). Nothing here touches votes or
# action labels.
VERSION_ORDER = "document"  # version_ordering.version_sort_key: the print number leads, the note's stage breaks a tie
