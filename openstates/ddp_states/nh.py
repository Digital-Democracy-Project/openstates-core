"""
New Hampshire's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Reader choice (OPEN-1790; replaces upstream's entry in openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS) ──────

# The legislature's page for a paper it holds no PDF of (every amendment: "billText.aspx?...&txtFormat=amend&id=
# 2025-0366s") is `<p class="doc-note">A PDF is not on file for this bill ... the text is shown below instead.</p>` and
# then `<main id="text"><pre>` with the paper's text. Upstream's HTML reader takes every `<p>` of the page, so it
# stored only the notice: all 243 amendment documents the archive created on 2026-12-23 are the same 149 characters
# ("New Bill Status Search / A PDF is not on file ..."), none the amendment. The ordinary text page (`txtFormat=ht`, no
# notice) holds the bill in `<p>` elements under the same `<main id="text">` and is read exactly as before.


def readers():
    """New Hampshire's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from lxml import html

    from openstates.fulltext.common import extract_from_p_tags_html, extract_sometimes_numbered_pdf

    def extract_nh_html(data: bytes, metadata: typing.Any) -> str:
        root = html.fromstring(data)
        if not root.xpath('.//p[@class="doc-note"]'):
            return extract_from_p_tags_html(data, metadata)  # an ordinary text page: unchanged
        # the "no PDF on file" page: the paper is the body of <main id="text">; a page with no body is no text (a gap),
        # never the notice itself
        body = "\n".join(main.text_content() for main in root.xpath('.//main[@id="text"]'))
        return body.replace("\r\n", "\n").strip()

    return {"application/pdf": extract_sometimes_numbered_pdf, "text/html": extract_nh_html}


# ── A paper whose stored text is the "no PDF on file" notice is not a version (OPEN-1814) ─────────────────────────────

# Before OPEN-1790's reader above, the archive stored only the page's notice for every amendment paper the legislature holds
# no PDF of: on the Mac replica (2026-12-23) 243 documents, all of New Hampshire, all the same 149 characters ("New Bill
# Status Search / A PDF is not on file for this bill -- the text is shown below instead."), all flagged a bill version.
# Such a paper has no text, so it is not a version of the bill: it must not be the latest (42 bills held only these papers
# at their top and tied; Ramon, 2026-12-23: "a stub is not a version"). Core's own hook for a paper that is not a version
# because of what its text is (`version_ordering.is_amendment_text`, read by `is_bill_version`) is this pattern: the archive
# stores `is_bill_version=false` for such a document, and api-v3 already leaves a flagged version out of latest/previous.
# The whole text must be the notice (the dash is an em dash in the stored text), so a paper that holds the notice AND text is
# a version. A paper filed later with its real text (or re-read by the OPEN-1790 reader) no longer opens like this and counts again.
# No other state has this text (0 of the replica's documents outside New Hampshire hold "A PDF is not on file").
AMENDMENT_TEXT_OPENING = re.compile(r"\A\s*New Bill Status Search\s+A PDF is not on file for this bill\s+\S+\s+the text is shown below instead\.\s*\Z")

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


# ── Which chamber's amended text is later (OPEN-1806) ─────────────────────────────────────────────────────────────────

# "As Amended by the House" and "As Amended by the Senate" (and their "(2nd)" copies) are all amendment stage with ordinal
# 0, so a bill holding two of them kept the database's row order: 75 bills tied at the top on the Mac replica
# (2026-12-23), 33 of them with these names. The links cannot be compared across chambers (the House link is
# `pdf.aspx?id=<N>&q=billVersion`, the Senate's the older `billText.aspx?...&v=SA&id=...`), so the rule reads the name and
# the bill's origin chamber, as Oklahoma's does: a bill is amended first by the chamber it started in and then by the other
# one, and a "(2nd)" paper follows the first paper of its own chamber. The ordinals keep the stage and move only the
# ordinal: the origin chamber's first paper stays 0.0, its "(2nd)" and the other chamber's first paper are 0.1, the other
# chamber's "(2nd)" is 0.2. The names do not say whether a chamber's "(2nd)" paper comes before or after the other
# chamber's first paper, and the key must still give every version a place, so one of them has to be chosen: this puts
# them level, which leaves the top of HB 1130, HB 1542 and HB 1571 (origin chamber's first and "(2nd)" paper plus the other
# chamber's first) tied, and not guessed. SB 557 holds both chambers' two papers and its other chamber's "(2nd)" paper
# ranks last by the same convention, which the names do not prove. A bill whose origin chamber the identifier does not give
# (a constitutional amendment, "CACR") keeps `note_stage`'s answer.
_AMENDED_BY_RE = re.compile(r"As Amended by the (House|Senate)( \(2nd\))?")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """New Hampshire's (stage, ordinal) for `version_ordering.version_sort_key`, given the version's note and the bill's
    origin chamber ("house" / "senate"), or None to keep `note_stage`'s. See the block comment above."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_AMENDMENT

    m = _AMENDED_BY_RE.fullmatch(note)
    if m is None or origin not in ("house", "senate"):
        return None
    ordinal = (0.0 if m.group(1).lower() == origin else 0.1) + (0.1 if m.group(2) else 0.0)
    return (STAGE_AMENDMENT, ordinal)


# ── Floor votes (OPEN-1603) ───────────────────────────────────────────────────────────────────────────────────────────

# The New Hampshire scraper's action rules give a floor vote such as "Ought to Pass: MA, VV; OT3rdg; ..." (Senate) or
# "Ought to Pass with Amendment 2025-3007h: MA VV ..." (House) both `passage` (`^Ought to Pass`) and
# `committee-passage-favorable` (`.*Ought to Pass`). On the Mac replica (2026-12-11, session 2026) all 1,274 `passage`
# actions, on 702 of the 1,386 bills, carried both; none had `passage` alone. The broker reads `committee-passage-favorable`
# first (In committee), so no New Hampshire bill ever reached Passed one chamber. A committee report ("Committee Report:
# Ought to Pass ...", 1,514 actions) carries only the committee label, and that is right. A floor vote is the chamber's
# passage, not a committee's recommendation: drop the committee label where `passage` is present, every other label as
# given.


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `committee-passage-favorable` on an action that also has `passage`, every other label as
    given."""
    if "passage" in classification:
        return [c for c in classification if c != "committee-passage-favorable"]
    return list(classification)
