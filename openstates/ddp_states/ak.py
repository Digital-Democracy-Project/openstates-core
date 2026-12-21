"""
Alaska's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536).
"""

import re
import typing

# ── Version names (OPEN-1333) ────────────────────────────────────────────────────────────────────────────────────────

# OPEN-1333: Alaska's version names are the legislature's own (akleg.gov's "Bill Text" list, passed through by the
# scraper), and 1,331 of the 34th Legislature's 1,529 versions (87.1%, over the Stage 3 ceiling) had no stage (Mac
# replica, 2026-12-06). A name is built from the bill, "<type> <number>" (types HB SB HJR SJR HCR SCR HR SR, and the
# resolutions HSCR and SSCR), with these parts in front of or behind it:
#   "CS" committee substitute ("CSHB 1(STA)", the committee's code in brackets), "SS" a substitute ("SSHB 13",
#   "CSSSHB 13(CRA)"), "HCS" / "SCS" the other chamber's committee substitute ("SCS CSHB 123(FIN)"), "CCS" a conference
#   committee substitute ("CCS HB 263"); " am" (" am S", " am H") the text as amended on the floor ("HB 110 am",
#   "CSHB 263(FIN) am"); and bracketed notes after it ("(efd fld H)", "(brf sup maj fld H)", "(reengrossed)") that
#   say what the chamber did and change nothing about which text it is.
# The bare "<type> <number>" is the bill as introduced (every one of the 850 is the site's text "A", the first).
# "Enrolled <bill>" already has its stage (the "enroll" rule).
# Each name's place in the order is the site's own version letter in the link (Hsid=HB0263C, see
# version_ordering.document_number); every bare name is "A", every Enrolled "Z", the rest rise in between.
_AK_VERSION_NAME = re.compile(
    r"(?P<chamber>[hsc]cs )?(?P<cs>cs)?(?P<ss>ss)?(?:hb|sb|hjr|sjr|hcr|scr|hr|sr|hscr|sscr) \d+"
    r"(?P<codes>(?:\([^)]*\))*)(?P<am> am(?: [hs])?)?(?P<notes>(?:\([^)]*\))*)"
)


def version_name_kind(note: str) -> typing.Optional[str]:
    """What kind of text an Alaska version name says it is: "introduced", "amendment" (a committee or floor substitute,
    or a text amended on the floor) or "conference" (a conference committee substitute); None for any other name,
    including a bare name with a bracketed note ("HCR 7(fld H)": which text that is, the name does not say; OPEN-1794 gives that
    one note a stage for Alaska in `version_note_stage` below).
    `note` as stored; "Enrolled <bill>" is not a name this reads."""
    m = _AK_VERSION_NAME.fullmatch(note.strip().lower())
    if not m:
        return None
    if m.group("chamber") == "ccs ":
        return "conference"
    if m.group("chamber") or m.group("cs") or m.group("ss") or m.group("am"):
        return "amendment"
    if m.group("codes") or m.group("notes"):
        return None
    return "introduced"


# OPEN-1794: a failed concurrent resolution is filed again with the chamber's "(fld H)" / "(fld S)" ("failed" in the House /
# the Senate) after its bare name: HCR 7, HCR 12, SCR 3 and SCR 15 each have exactly two versions, "HCR 7" and
# "HCR 7(fld H)" (Mac replica, 2026-12-21; the 4 of the 1,529 versions with no stage). The copy is the introduced text with the
# chamber's note in its header (the stored text is 7 characters longer, nothing else differs; no amendment or substitute
# exists for these four), so it reads as introduced, like its bare sibling. Only this note on a bare name: any other
# bracketed note on a bare name ("(efd add)", a committee code) stays unstaged, and a name with "CS", "SS", "am" or a
# chamber prefix keeps `version_name_kind`'s answer. `version_ordering.version_stage` reads this for Alaska only
# (`version_note_stage`); `version_name_kind` is unchanged.
_AK_FLD_COPY = re.compile(r"(?:hb|sb|hjr|sjr|hcr|scr|hr|sr|hscr|sscr) \d+\(fld [hs]\)")


def version_note_stage(note: str) -> typing.Optional[typing.Tuple[int, float]]:
    """Alaska's (stage, ordinal) for a bare bill name whose only note is "(fld H)" or "(fld S)", for
    `version_ordering.version_stage`; None for every other name (it keeps `note_stage`'s)."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_INTRODUCED

    if _AK_FLD_COPY.fullmatch(note.strip().lower()):
        return (STAGE_INTRODUCED, 0.0)
    return None


# ── Reader choice (OPEN-979) ─────────────────────────────────────────────────────────────────────────────────────────


def readers():
    """Alaska's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext import DoNotDownload
    from openstates.fulltext.ak import handle_alaska_html

    # OPEN-979: the BASIS text page is the source, read without margin numbers or bracketed deletions (see
    # fulltext/ak.py). Each version's PDF is not read ("application/pdf"); the scraper also
    # tags a bill's documents (sponsor statements, fiscal notes) with the bare type "pdf", which no text step reads.
    return {"text/html": handle_alaska_html, "application/pdf": DoNotDownload, "pdf": DoNotDownload}
