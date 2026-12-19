"""
Oklahoma's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

from openstates.ddp_states._text import HYPHEN_WRAP_SPACE, SENTENCE_BREAK


# ── Action labels (OPEN-1244, PLAN-state-specific-handling §5.4) ─────────────────────────────────────────────────────


# OPEN-1244: a vetoed Oklahoma bill becomes law when both chambers vote to override the veto. The Governor's veto goes
# back to the chamber the bill came from; each chamber then records "Veto overridden:  Ayes: <n>  Nays: <n>" (a lost
# vote is "Veto override failed:  Ayes: ..."), and when the second chamber has overridden, the bill is "Filed with
# Secretary of State" with no further line. The scraper labels each passed override `veto-override-passage` and nothing
# says the bill is law, so the stage reader (ddp-broker-py `bill_stage`, which leaves Vetoed only for a later signature
# or `became-law`; `veto-override-passage` makes no entry, once per chamber) kept 51 of the 114 vetoed bills at Vetoed.
# Read on the Mac replica (sessions 2025 and 2026, 2026-12-03): 109 passed overrides in 58 bills; the 51 with both
# chambers' overrides each end "Filed with Secretary of State"; the other 7 passed one override, all in the bill's own
# chamber (the first vote), and no second. Verified on oklegislature.gov (BillInfo) for HB 1576, SB 443 and SB 713, and
# HB 1521 (one override, no filing). The second chamber is the one that does not match the identifier's prefix (H for
# the House, S for the Senate). Resolutions are not vetoed, so an override line only ever belongs to a bill.
_OK_OVERRIDE_PASSED = re.compile(r"\AVeto overridden:\s+Ayes:", re.IGNORECASE)
_OK_ORIGIN_CHAMBER = {"H": "lower", "S": "upper"}


def classify_bill_action(
    *,
    identifier: typing.Optional[str],
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels given its bill: the passed veto override of the chamber the bill did not come from is
    `became-law` as well (the second override completes it). Every other action keeps its labels."""
    labels = list(classification)
    origin = _OK_ORIGIN_CHAMBER.get((identifier or "").strip()[:1].upper())
    if (
        origin
        and chamber in ("lower", "upper")
        and chamber != origin
        and _OK_OVERRIDE_PASSED.match((description or "").strip())
        and "became-law" not in labels
    ):
        labels.append("became-law")
    return labels


# ── Version rules (OPEN-788) ─────────────────────────────────────────────────────────────────────────────────────────


# OPEN-788: the bill page on oklegislature.gov (BillInfo.aspx) has a "Versions" table and, beside it, the papers
# offered along the way under "Floor Amendments (House|Senate)", "Committee Amendments (House|Senate)" and "Sub
# Committee OR Policy Committee Recommendations (House)". The scraper stores all of them as versions
# (scrapers/ok/bills.py, scrape_amendments). These are motions, not versions of the bill (read on the site's pages and
# the stored texts, Mac replica, 2025 and 2026 sessions, 2026-11-23):
#   "<N> Floor Amendment by <MEMBER>" (FLOOR AMENDMENTS/House/... FA<N>), "<N>  Amendment to Amendment by <MEMBER>"
#   (... FA<N>-A<M>): a member's floor amendment or floor substitute in the House, adopted or not.
#   "HB1001 (4-29-25) (THOMPSON) RT FA1.PDF" (FLOOR AMENDMENTS/Senate/...): the same in the Senate, named after its
#   file ("FS" floor substitute, "RT" title amendment, "WD" withdrawn); the prefix is one of Oklahoma's measure types.
#   "Committee Amendment[ <N>]": in the Senate the committee's proposed substitute (Senate/... PCS<N>.PDF; 357 of the
#   422 bills with one also have the adopted "Committee Substitute" / "Senate Committee Substitute for House Bill",
#   which stays a version), in the House a member's amendment in committee (House/... FULLAMD<N>).
#   "Proposed Policy Committee Substitute <N>", "Proposed Committee Substitute (full committee) <N>", "(sub
#   committee) <N>", "Proposed ... Committee Amendment ... <N>" and their "- Amendment <M>", "Amendment to ...": the
#   substitutes and amendments proposed in a House committee ("PROPOSED COMMITTEE SUBSTITUTE"); the one the committee
#   adopts is its "... Recommendation" or "House Committee Substitute", which stay versions.
# The bill's texts stay versions: "Introduced", the recommendations and committee substitutes, "Floor (House|Senate)",
# "Engrossed", "Amended And Engrossed", the conference committee substitutes and "Enrolled (final version)".
_OK_SENATE_FLOOR_AMENDMENT_FILE = (
    r"(?:hb|sb|hjr|sjr|hcr|scr|hr|sr)\d+ \(\d{1,2}-\d{2}-\d{2}\) \([a-z][a-z' .-]*\) +(?:(?:fs|rt) )?(?:wd)?fa[1-9]\d*(?: \(\d+\))?\.pdf"
)

PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:"
    r"[1-9]\d* +(?:floor amendment|amendment to amendment) by .+"
    r"|committee amendment(?: [1-9]\d*)?"
    r"|proposed (?:policy committee (?:substitute|amendment)|committee (?:substitute|amendment) \((?:full|sub) committee\))"
    r" [1-9]\d*(?: - amendment [1-9]\d*)?"
    r"|proposed policy committee recommendation - - amendment [1-9]\d*"
    r"|amendment to (?:proposed committee substitute \((?:full|sub) committee\) [1-9]\d*|sub committee recommendation)"
    r"|" + _OK_SENATE_FLOOR_AMENDMENT_FILE + r")\Z",
    re.IGNORECASE,
)


# OPEN-788: Oklahoma's versions carry no date and the same name comes at a different point for a House bill and a
# Senate bill: "Floor (House)" (FLR/HFLR, "HOUSE OF REPRESENTATIVES - FLOOR VERSION") is the text the House committee
# reported, placed on the House floor; for a House bill it comes before "Engrossed", for a Senate bill after it. So the
# order of a committee text depends on whether its chamber is the bill's own (origin_chamber of the identifier). Read
# on the bill pages' version dates and histories (HB 1002, HB 4478, 2026-11-23):
#   House: "Sub Committee Recommendation" / "Policy Committee Recommendation" (the text an Appropriations and Budget
#   subcommittee or a policy committee recommends to the full committee: "Recommendation to the full committee; Do
#   Pass, amended by committee substitute"), then the full committee's "House Committee Substitute" ("... for Senate
#   Bill" on a Senate bill), then "Floor (House)".
#   Senate: "Committee Substitute" ("Senate Committee Substitute for House Bill" on a House bill), then "Floor (Senate)".
# In its own chamber such a text is an amendment-stage text, in that order. In the second chamber it comes after
# "Engrossed" (chamber passage, 0) and before "Amended And Engrossed" (the second chamber's engrossed amendments) and
# the conference committee substitutes (0.25 and up, note_stage's "conference" rule), which come before "Enrolled".
_CHAMBER_TEXTS = {
    "sub committee recommendation": ("house", 0),
    "policy committee recommendation": ("house", 0),
    "house committee substitute": ("house", 1),
    "house committee substitute for senate bill": ("house", 1),
    "floor (house)": ("house", 2),
    "committee substitute": ("senate", 1),
    "senate committee substitute for house bill": ("senate", 1),
    "floor (senate)": ("senate", 2),
}


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Oklahoma's (stage, ordinal) for `version_ordering.version_sort_key`, given the version's note and the bill's
    origin chamber ("house" / "senate"), or None to keep `note_stage`'s. See the block comment above."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_CHAMBER_PASSAGE

    lowered = note.lower()
    if lowered == "amended and engrossed":
        return (STAGE_CHAMBER_PASSAGE, 0.1)
    if lowered not in _CHAMBER_TEXTS or origin not in ("house", "senate"):
        return None
    chamber, step = _CHAMBER_TEXTS[lowered]
    if chamber == origin:
        return (STAGE_AMENDMENT, float(step))
    return (STAGE_CHAMBER_PASSAGE, 0.01 * (step + 1))


# ── Reader choice (OPEN-914; replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ─────


# OPEN-914: upstream reads Oklahoma's PDFs with `extract_sometimes_numbered_pdf`: a paper with margin line numbers on
# more than 10% of its lines is read with `extract_line_numbered_pdf`, which keeps only the lines that start with a
# number. Oklahoma prints margin numbers 1-24 on every page, but pdftotext does not put them beside every line of
# text: the title paragraph's numbers sit on every other line ("9   An Act relating to debtors and creditors; creating"
# / "    the Uniform Assignment for Benefit of Creditors Act;" / "10  defining terms; ..."), a number is sometimes
# printed on a line of its own above the text ("B. The Board is authorized and empowered to:" and the items 1 and 2
# under it, SB 439 introduced), and a few lines hold a heading or a short continuation ("and", "FOR"). Every such line,
# a whole paragraph in places, was dropped. Read on the Mac's archive copy, 251 sampled Oklahoma PDFs (2026-11-27):
# 97 lose 5% or more of their body lines and 35 lose 10% or more (SB 374 introduced 200 of 792).
# A line without a number between the first and the last numbered line of the paper is body text and is kept, as
# Missouri's reader keeps the House's line 1 (OPEN-908). What is not body, as before, stays out: a line that is only a
# number, and the running header or footer a page repeats ("Req. No. 1140  Page 1", "ENGR. H. B. NO. 3588  Page 2",
# "SENATE FLOOR VERSION - SB1 SFLR", "BOLD FACE denotes Committee Amendments."): an unnumbered line among the first
# two or last three text lines of a page whose text, digits aside, is among those lines on three or more pages (the
# footer is printed in pieces, so it is not always the very last line), or that ends "Page <n>" (so a two-page paper's
# footer goes too). Only those occurrences go: the same words in the middle of a page stay.
_NUMBERED = re.compile(r"\s*\d+\s+(.*)")
_BARE_NUMBER = re.compile(r"\s*\d+\s*\Z")
_PAGE_EDGES_TO_REPEAT = 3  # pages that must share an edge line for it to be a running header or footer
_HEAD_LINES, _FOOT_LINES = 2, 3
_PAGE_FOOTER = re.compile(r"(?:\A| )Page 0\Z")


def _running_key(line: str) -> str:
    """A line's text with digits blanked and spacing collapsed, so "Page 1" and "Page 12" are one footer."""
    return " ".join(re.sub(r"\d+", "0", line).split())


def _running_lines(lines: typing.List[str]) -> typing.Set[int]:
    """The indexes of the unnumbered lines that are a running header or footer: at the top or bottom of their page, with
    text (digits aside) that sits there on three or more pages, or ending "Page <n>" (a page footer even in a paper of
    two pages). Only those occurrences, not the same text mid-page."""
    pages: typing.List[typing.List[int]] = [[]]
    for i, line in enumerate(lines):
        if "\f" in line:  # pdftotext puts a form feed at the start of a page's first line
            pages.append([])
        if line.strip() and not _BARE_NUMBER.match(line.replace("\f", "")):
            pages[-1].append(i)
    edges: typing.Dict[str, typing.Set[int]] = {}
    at_edge: typing.List[typing.Tuple[int, int]] = []
    for n, page in enumerate(pages):
        for i in page[:_HEAD_LINES] + page[-_FOOT_LINES:]:
            if not _NUMBERED.match(lines[i].replace("\f", "")):
                edges.setdefault(_running_key(lines[i]), set()).add(n)
                at_edge.append((i, n))
    return {
        i
        for i, _ in at_edge
        if len(edges[_running_key(lines[i])]) >= _PAGE_EDGES_TO_REPEAT or _PAGE_FOOTER.search(_running_key(lines[i]))
    }


def extract_ok_pdf(data: bytes, metadata: typing.Any) -> str:
    # imported at call time: openstates.fulltext builds its reader table from this module
    from openstates.fulltext.utils import pdfdata_to_text

    text = pdfdata_to_text(data)
    lines = text.split("\n")
    # upstream's switch between the numbered and the plain reading, unchanged (`extract_sometimes_numbered_pdf`)
    # (counted over the whole text, as upstream does: its `\s+` can run across a line break)
    numbered = re.findall(r"^\s*\d+\s+(.*)", text, flags=re.MULTILINE)
    if len(numbered) / len(lines) <= 0.10:
        return text
    at = [i for i, line in enumerate(lines) if _NUMBERED.match(line)]
    if not at:
        return ""  # as `extract_line_numbered_pdf` returns
    first, last = at[0], at[-1]
    running = _running_lines(lines)
    # OPEN-1766: a floor version ends "COMMITTEE REPORT BY: <committee>" (numbered) and, printed right under it with no
    # margin number, "OVERSIGHT, dated 04/23/2025 - DO PASS, As Amended." (the committee's outcome): the lines that
    # continue the last numbered line, up to the first blank line, are body text too.
    end = last
    while end + 1 < len(lines) and lines[end + 1].strip() and not _NUMBERED.match(lines[end + 1]):
        end += 1
    kept = []
    for i, line in enumerate(lines):
        match = _NUMBERED.match(line)
        if match:
            kept.append(match.group(1))
        elif (
            first < i <= end
            and line.strip()
            and not _BARE_NUMBER.match(line)
            and i not in running
        ):
            kept.append(line.strip())
    return "\n".join(kept)


def readers():
    """Oklahoma's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.al import read_without_struck_text

    # OPEN-1246: struck-out words removed by Alabama's reader, see fulltext/al.py.
    return {"application/pdf": read_without_struck_text(extract_ok_pdf)}


# ── Pre-diff text cleaning (OPEN-1245) ───────────────────────────────────────────────────────────────────────────────


# OPEN-1245: what Oklahoma's stored comparisons list as changed that is not a change. The PDFs print "SECTION 1.     NEW
# LAW     A new section" and the "By:" line with a different number of spaces from one print to the next, wrap lines at
# a different word when a few words are added, and carry blank lines. OPEN-1229 read all 8,296 stored comparisons (Mac
# replica, 2026-12-03, 1,693,405 changed lines): 53.1% are spacing-only changes and 4,038 comparisons are 95% or more
# such lines. One rule, the Missouri/Maryland one (shared with them in `_text.py`): the words are joined on single
# spaces, the space a wrap leaves after a hyphen or slash is dropped, and each sentence goes on its own line, so a
# different run of spaces, line width or blank line is not a changed line. No word is changed; the stored text is not.
# Replay of all 8,297 stored pairs (scripts/open1245_compare_ok_spacing.py): changed lines 1,693,405 -> 397,596; re-spaced
# line pairs 889,254 -> 0; 8,262 comparisons shrink, 12 stay, 22 grow (an edited sentence is one longer line), none
# that was empty becomes non-empty; no character but white space changes. The cover block and the signature and
# certification pages still show (not this ticket).
def _clean_ok_text(text: str) -> str:
    """Oklahoma's comparison text: the words on single spaces, a wrapped hyphen or slash joined, one sentence per line
    (OPEN-1245)."""
    words = " ".join(text.split())
    words = HYPHEN_WRAP_SPACE.sub(lambda m: m.group(1) or m.group(0), words)
    return "\n".join(part for part in SENTENCE_BREAK.split(words) if part)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Oklahoma's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`, OPEN-1245). Exactly one
    underscored cleaner is called (the manifest's `quality.diff_cleaner: clean_ok_text`, read by ddp-open-states'
    check-jurisdiction-drift.py); a later Oklahoma cleaner extends `_clean_ok_text`, it does not add a second
    underscored call."""
    return _clean_ok_text(prior_text), _clean_ok_text(raw_text)
