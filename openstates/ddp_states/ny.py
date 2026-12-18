"""
New York's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import collections
import difflib
import re
import typing

# ── Version names (OPEN-1529) ─────────────────────────────────────────────────────────────────────────────────────────

# New York's scraper names each version after the bill number it was printed under. All 121
# versions of the Fargate probe sample (2025-2026 session, read 2026-12-10) had no stage. Read there, link by link:
#   a plain number ("S77", "A21"; 100 of the 121): the link is the printed bill as introduced (assembly.state.ny.us
#     printbill, bn=S77), so the introduced text;
#   a number with one trailing capital letter ("S88A", "S28C"; 21 of the 121: 15 A, 4 B, 2 C): the link is the Senate's PDF of that
#     amendment (legislation.nysenate.gov/pdf/bills/2025/S88A). The letter counts the amendments (A the first, B the
#     second, C the third: S28 has S28A, S28B and S28C), so it is the amendment stage with ordinal 1.0, 2.0, 3.0.
# Exact shapes only: "S" or "A" (the two bill prefixes), digits, at most one capital letter.
#
# Resolutions (OPEN-1586): the same scraper names a resolution after its number under one prefix letter. Read from the
# 2025-2026 session's stored data (4,002 versions, every one the only version of its bill, each with the two links a
# bill has: assembly.state.ny.us printbill and legislation.nysenate.gov/pdf/bills/<year>/<name>):
#   J (2,321) Senate resolution, K (1,601) Assembly resolution: the commending and memorializing resolutions;
#   R (50) Senate and E (19) Assembly procedural resolutions: house rules, officer elections, budget resolutions,
#     itemized-grantee plans (the Senate PDF for R1 is headed "Senate Resolution No. 1");
#   B (5) Senate and C (6) Assembly concurrent resolutions (bill classification "concurrent resolution": the
#     adjournment, Regents and Executive Order ones), a B and a C often substituted for each other.
# The printed text of every one is its introduced text (the Senate PDF for J10 is "Senate Resolution No. 10",
# "BY: Senator ORTT"). None has a trailing letter in the stored data and the Senate site answers 404 for J10A and K10A,
# so a resolution has no amendment letters that we know of: a resolution name with a letter stays unstaged, not guessed.
# E and C names reached a stage by `note_stage` already, but a wrong one (engrossed, committee substitute); the rule
# below gives them introduced too. `version_ordering.version_stage` reads this for New York only (`version_note_stage`).
_BILL_NOTE = re.compile(r"[AS][1-9][0-9]*([A-Z]?)")
_RESOLUTION_NOTE = re.compile(r"[BCEJKR][1-9][0-9]*")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """New York's (stage, ordinal) for a version name, for `version_ordering.version_stage`; None for a name this
    does not know (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT, STAGE_INTRODUCED

    if _RESOLUTION_NOTE.fullmatch(note):
        return (STAGE_INTRODUCED, 0.0)
    match = _BILL_NOTE.fullmatch(note)
    if match is None:
        return None
    letter = match.group(1)
    if not letter:
        return (STAGE_INTRODUCED, 0.0)
    return (STAGE_AMENDMENT, float(ord(letter) - ord("A") + 1))


# ── Pre-diff text cleaner (OPEN-1643) ─────────────────────────────────────────────────────────────────────────────

# Measured over every stored New York comparison on the Mac replica (2026-12-12, 4,781 comparisons: each amendment
# letter against the version before it; the stored text is the PDF's, no cleaner ran). 15% of the 1,189,721 changed
# lines were layout, not law (180,896 by the patterns below; Website Upgrades counted 186,050 on OPEN-1083).
# What the cleaner takes out of both sides before the line diff (the stored text is never changed, only the two
# copies the diff reads):
#   * spacing: the PDF pads and re-pads lines ("Section 1.     Section 1399-aa" against "Section 1. Section 1399-aa";
#     the columns of a budget table), so every run of white space is one space, and blank lines (and the form feed a
#     page break leaves) are dropped;
#   * the budget bills' page-footer tracking code, a line of its own ("12553-09-5", sometimes "LBD12553-09-5"), one on
#     every page and different in every version, and the table rule lines ("------", "======"). Read on all 60
#     documents that have such a line: 52 budget documents print one code 10 or more times (a running footer) and the
#     8 older-layout ones print one "LBD" code. A bare code is therefore taken out only when the same code is printed
#     at least twice in the document (a one-off identifier in a bill's words stays);
#   * the leaked tail of the bill title: 118 of the 8,336 compared documents begin in the middle of the title ("of the
#     laws of 2006 amending the education law and the public") or with the history phrase "-- committee discharged,
#     bill amended, ordered reprinted as amended", because the reader's title cut left it in. Whatever stands before the
#     first "Section 1." line (within the first eight lines) is the title's tail, not the bill. Follow-up (2026-12-18):
#     when BOTH versions begin with such a tail, the two tails are compared (a changed list of the laws a bill amends is
#     a changed title), with the history phrase ("-- ...") left out; a tail on one version only is the reader's cut
#     (of the 19 one-sided cases among the comparisons that lost a line, 5 had the same words further down the other
#     version) and stays out, unless `_keep_one_sided_tail` finds it is real (Ramon, 2026-12-18: a one-sided tail that
#     names a repeal or amendment the body really makes is signal and stays in; 4 of the 19: A 1590 A, S 2392 A,
#     A 3665 A, S 590 A);
#   * eight Senate and Assembly documents were read in the older whole-page layout (the header "STATE OF NEW YORK ...
#     IN SENATE / March 27, 2025 / Introduced by ... AN ACT to ... do enact as follows:", a margin line number on every
#     line, "S. 6956--B   2" at the top of every page, the "EXPLANATION--" legend) against a plain version without it:
#     for those, the header through "do enact as follows:", the margin numbers, the page-number lines and the legend
#     are taken out too;
#   * a line of the new text that only changes capital letters ("new title 7-a" against "new title 7-A"): it is made
#     the prior text's line so the comparison does not show it (Ramon, 2026-12-05, for Mississippi, OPEN-1263: the
#     comparison should stop showing capital-letters-only differences).
# Not removed: re-wrapped paragraphs (the same words, the line break moved: the word view's job), and the bill's own
# words. New York keeps deleted old law in [square brackets]; they stay.
_NY_FOOTER_RE = re.compile(r"(?:LBD)?\d{5}-\d{2}-\d")
_NY_RULE_RE = re.compile(r"(?= *(?:[-=_] *){4})[-=_ ]+")
_NY_SECTION_ONE_RE = re.compile(r"(?:Section|\u00a7) ?1\.")
_NY_LEAK_REGION_LINES = 8
_NY_OLD_LAYOUT_START = "STATE OF NEW YORK"
_NY_OLD_LAYOUT_HEADER_LINES = 60
_NY_ENACTING_END = "do enact as follows:"
_NY_MARGIN_NUMBER_RE = re.compile(r"^\d{1,3}(?= {2,}\S)")
_NY_PAGE_HEADER_RE = re.compile(r"[SA]\. ?\d+(?:--?[A-Z])? +\d{1,3}")
_NY_LEGEND_START = "EXPLANATION--Matter in italics"
_NY_LEGEND_TAIL = "[ ] is old law to be omitted."


def _clean_ny_parts(text: str) -> typing.Tuple[typing.List[str], typing.List[str]]:
    """One side's (title tail, lines), cleaned as the block comment above says; the tail is empty when the text does
    not begin in the middle of the title."""
    raw_lines = text.split("\n")
    first_line = next((" ".join(x.split()) for x in raw_lines if x.strip()), "")
    old_layout = first_line.startswith(_NY_OLD_LAYOUT_START)
    if old_layout:
        end = next(
            (i for i, x in enumerate(raw_lines[:_NY_OLD_LAYOUT_HEADER_LINES]) if _NY_ENACTING_END in x),
            None,
        )
        if end is not None:
            raw_lines = raw_lines[end + 1 :]
    footer_counts = collections.Counter(
        line for line in (" ".join(x.split()) for x in raw_lines) if _NY_FOOTER_RE.fullmatch(line)
    )
    kept: typing.List[str] = []
    after_legend = False
    for line in raw_lines:
        line = line.lstrip("\x0c")
        if old_layout:
            line = _NY_MARGIN_NUMBER_RE.sub("", line, count=1)
        line = " ".join(line.split())
        if not line or _NY_RULE_RE.fullmatch(line):
            continue
        if _NY_FOOTER_RE.fullmatch(line) and (line.startswith("LBD") or footer_counts[line] >= 2):
            continue
        if old_layout and _NY_PAGE_HEADER_RE.fullmatch(line):
            continue
        # the legend is two lines ("EXPLANATION--Matter in italics ... brackets" / "[ ] is old law to be omitted.")
        if old_layout and line.startswith(_NY_LEGEND_START):
            after_legend = True
            continue
        if after_legend and line == _NY_LEGEND_TAIL:
            after_legend = False
            continue
        after_legend = False
        kept.append(line)
    tail: typing.List[str] = []
    if not old_layout:
        first = next(
            (i for i, line in enumerate(kept[:_NY_LEAK_REGION_LINES]) if _NY_SECTION_ONE_RE.match(line)),
            None,
        )
        if first:
            tail, kept = kept[:first], kept[first:]
    return tail, kept


def _clean_ny_side(text: str) -> typing.List[str]:
    """One side's lines, cleaned as the block comment above says (the title tail is cut)."""
    return _clean_ny_parts(text)[1]


def _case_key(line: str) -> str:
    """The line in lower case, to compare lines that may differ only by capital letters (as Mississippi's does): a
    line whose lower-case form has another length is its own key, so it matches only itself."""
    lowered = line.lower()
    return lowered if len(lowered) == len(line) else line


_NY_LAW_NAME_RE = re.compile(r"\b((?:[a-z]+ ){1,5}?law)\b")
_NY_LAW_NAME_LEAD = ("the ", "of ", "and ", "to ", "amending ", "amend ")


def _ny_flat(lines: typing.Iterable[str]) -> str:
    """Lines joined on one line, lower case, a word the PDF broke across two lines ("ceil-" / "ings") mended."""
    return re.sub(r"-\s+(?=[a-z])", "", " ".join(lines).lower())


def _keep_one_sided_tail(tail: typing.List[str], tail_body: typing.List[str], other_body: typing.List[str]) -> bool:
    """Is a title tail on ONE version only real? Yes when all of: (1) it is more than the history phrase ("-- ...");
    (2) no tail line is in the other version's body (a line that is, is the title the other print also has: the reader's
    cut; a leading "of the laws of YYYY," is not counted); (3) it names a "... law" whose name is in the lines added or
    removed between the two bodies (the body really changed what that law does). A judgement rule fitted on the 19
    one-sided cases that lost a line (OPEN-1643); decided from the two texts alone."""
    lines = [x for x in tail if not x.startswith("--")]
    other = _ny_flat(other_body)
    for line in lines:
        key = re.sub(r"^of the laws of \d{4},? ", "", _ny_flat([line.rstrip("-")]))
        if key and key in other:
            return False
    names = set()
    for found in _NY_LAW_NAME_RE.findall(_ny_flat(lines)):
        while found.startswith(_NY_LAW_NAME_LEAD):
            found = found.split(" ", 1)[1]
        if found != "law":  # "the law" names no law
            names.add(found)
    changed = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, other_body, tail_body, autojunk=False).get_opcodes():
        if op != "equal":
            changed += other_body[i1:i2] + tail_body[j1:j2]
    flat = _ny_flat(changed)
    return any(name in flat for name in names)


def _clean_ny_text(prior_text: str, raw_text: str) -> typing.Tuple[str, str]:
    """Both sides of New York's comparison, cleaned (block comment above); a line of the new text that is the prior
    text's line apart from capital letters is made that line."""
    prior_tail, prior = _clean_ny_parts(prior_text)
    raw_tail, raw = _clean_ny_parts(raw_text)
    if prior_tail and raw_tail:
        # both prints begin in the middle of the title: the two tails are the same part of the title, so a change in
        # it is a change of the bill's title (OPEN-1643 follow-up); the history phrase ("-- committee discharged,
        # bill amended, ordered reprinted as amended") is dropped. A tail on one side only is the reader's cut, unless
        # `_keep_one_sided_tail` finds it real.
        prior = [x for x in prior_tail if not x.startswith("--")] + prior
        raw = [x for x in raw_tail if not x.startswith("--")] + raw
    elif prior_tail and _keep_one_sided_tail(prior_tail, prior, raw):
        prior = [x for x in prior_tail if not x.startswith("--")] + prior
    elif raw_tail and _keep_one_sided_tail(raw_tail, raw, prior):
        raw = [x for x in raw_tail if not x.startswith("--")] + raw
    exact = set(prior)
    by_case: typing.Dict[str, str] = {}
    for line in prior:
        by_case.setdefault(_case_key(line), line)
    raw = [line if line in exact else by_case.get(_case_key(line), line) for line in raw]
    return "\n".join(prior), "\n".join(raw)


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """New York's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`)."""
    return _clean_ny_text(prior_text, raw_text)
