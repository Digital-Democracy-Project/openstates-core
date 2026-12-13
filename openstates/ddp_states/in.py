"""
Indiana's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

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
