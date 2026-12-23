"""
Oregon's per-state rules (PLAN-state-specific-handling §4.2, epic OPEN-536; OPEN-554 moved them here
unchanged from the generic code that used to hold them).
"""

import re
import typing


# ── B-Engrossed after A-Engrossed (OPEN-1807) ────────────────────────────────────────────────────────────────────────
# The letter counts the engrossings: "A-Engrossed" is the bill as the first chamber amended it, "B-Engrossed" the bill
# engrossed again after the next amendments. `note_stage` gives every "<letter>-Engrossed" the same (CHAMBER_PASSAGE,
# 0.0), no date, so a bill holding both tied on every part of the sort key and "latest" followed row order (Mac replica,
# 2026-12-23: 39 bills hold both, SB 1537 has them as its top pair; the other 38 have the Enrolled paper above them).
# A is 0.0 as before, B 1.0, C 2.0. A note that only ends in "-Engrossed" ("Minority Report A-Engrossed", "House
# Amendments to A-Engrossed") is not this shape and returns None.
_OR_ENGROSSED_RE = re.compile(r"\A([A-Z])-Engrossed\Z")


def version_rank(note: str, origin: typing.Optional[str]) -> typing.Optional[typing.Tuple[int, float]]:
    """Oregon's (stage, ordinal) for `version_ordering.version_sort_key` for "<letter>-Engrossed", or None to keep
    `note_stage`'s. `origin` is not needed."""
    # imported at call time: version_ordering imports this module
    from openstates.utils.version_ordering import STAGE_CHAMBER_PASSAGE

    match = _OR_ENGROSSED_RE.match(note.strip())
    if match is None:
        return None
    return (STAGE_CHAMBER_PASSAGE, float(ord(match.group(1)) - ord("A")))


# ── Action labels (OPEN-841, PLAN-state-specific-handling §5.4) ──────────────────────────────────────────────────────


# Found by the bill-stages check of Oregon's go-live (OPEN-589) on the Mac replica (2026-11-24, session 2026R1, 3,912
# stored actions on 304 bills). The scraper's categorizer (`scrapers/or/bills.py`, `action_classifiers`) gets the
# floor's result wrong in two ways:
#
# * "Speaker signed." / "President signed." (153 lines each) are labelled `passage`. They are the presiding officers
#   signing the enrolled bill after both chambers passed it, not a vote, so they lose `passage` (as Nebraska's
#   "President/Speaker signed", ne.py). Without this, "Passed both chambers" is reached by the signatures.
# * The chamber's result is sometimes printed on its own line: "Third reading. Carried by <member>." and then "Passed."
#   (HB 4134, 4145, 4014, SB 1507, 1599: 5 lines, House, each after a third reading or a failed motion to re-refer),
#   and a special order is read with "Read as Special Order of Business. Carried by <members>. Adopted." (HCR 201),
#   which the categorizer's "Read. ... Adopted" shape does not match. Neither got `passage`, so the bill's first passage
#   was the other chamber's. They get it.
# * "House concurred in Senate amendments and repassed bill." (14 lines) / "Senate concurred in House amendments and
#   repassed bill." (9 lines, 23 bills in all) carry no label. That is the originating chamber's vote to accept the
#   other chamber's amendments and pass the amended bill again, its final vote on the bill (no later floor vote is
#   stored on any of the 23; the signatures follow), so it gets `passage` (Ramon, 2026-11-24, OPEN-841 comment 23171).
#   These two are the only concurrence lines stored; a concurrence without "repassed bill" gets nothing.
#
# The floor result is a reading line ("Third reading", "Final reading", "Read", each possibly "as Special Order of
# Business", possibly after "Rules suspended.") whose last sentence is "Passed." or "Adopted.", or a bare "Passed."
# line, matched to the end of the line. Every other line, and every other label, is as given; a reading line without a
# result ("Third reading. Carried by X.") or with "Failed." gets no `passage`.
_PRESIDING_OFFICER_SIGNED = re.compile(r"^(?:Speaker|President) signed\b", re.I)
_READING_LINE = (
    r"^(?:Rules suspended\.\s+)?(?:Third reading|Final reading|Read)(?: as Special Order of Business)?\..*\.\s+"
)
_FLOOR_RESULT = re.compile(_READING_LINE + r"(?:Passed|Adopted)\.\Z|^Passed\.\Z", re.I)
# A floor vote the bill lost carries no `failure`: "Third reading. Carried by <member>. Failed." (HB 4098, its
# only third reading: roll call 28-30) is stored with `reading-3` alone, and the bare "Failed." line OLIS adds when
# that failure becomes final (HB 4098, 03-07, the session's last day, after a member's notice of possible
# reconsideration lapsed; no roll call of its own) with no label. Both get `failure` (Ramon, 2026-11-24). They are
# the only two such lines stored. The "Motion to ... failed." lines (substitute the minority report, refer, re-refer,
# withdraw from committee, move on the calendar: 23 lines) decide a motion, not the bill, and get nothing.
_FLOOR_FAILED = re.compile(_READING_LINE + r"Failed\.\Z|^Failed\.\Z", re.I)
_CONCURRED_AND_REPASSED = re.compile(
    r"\A(?:House|Senate) concurred in (?:House|Senate) amendments and repassed bill\.\Z"
)


def classify_action(
    *,
    description: typing.Optional[str],
    classification: typing.Sequence[str],
    chamber: typing.Optional[str],
    date: typing.Optional[str],
) -> typing.List[str]:
    """An action's labels: no `passage` on a presiding officer's signature, `passage` on a floor result line and on
    a concurrence that repasses the bill, `failure` on a floor vote the bill lost, every other label as given."""
    text = description or ""
    labels = list(classification)
    if _PRESIDING_OFFICER_SIGNED.match(text):
        labels = [c for c in labels if c != "passage"]
    elif (_FLOOR_RESULT.match(text) or _CONCURRED_AND_REPASSED.match(text)) and "passage" not in labels:
        labels.append("passage")
    if _FLOOR_FAILED.match(text) and "failure" not in labels:
        labels.append("failure")
    return labels


# ── Version rules (OPEN-846) ─────────────────────────────────────────────────────────────────────────────────────────


# OPEN-846: beside the bill's texts ("Introduced", "A-Engrossed", "B-Engrossed", "C-Engrossed", "Enrolled": 652
# documents), the scraper (scrapers/or/bills.py) stores amendment papers as versions. None is a text of the bill;
# each is a list of line edits to one ("On page 1 of the printed bill, line 10, delete ... and insert ..."). Read on
# every stored Oregon document, Mac replica, 2026R1, 2026-11-23 (1,085 documents, 433 of them papers):
#   "<House|Senate> [Minority ]Amendments to <Introduced|A-Engrossed|B-Engrossed>": the amendments a committee
#   reported (or its minority offered), from the measure's documents (MeasureDocument/<bill>/House Amendments to
#   Introduced), 207 documents.
#   "Minority Report [to ]<A-Engrossed|B-Engrossed>": a committee minority's report, 11.
#   "<committee code> Amendment -<N>" ("HED Amendment -A2", "JWM Amendment -B26", "SECBH Amendment -1"): a committee's
#   proposed amendment, from Downloads/ProposedAmendment/<id>, 215.
# They now drop out of the comparison chain, and the next real text compares with the last real one (recompute dry
# run, Mac replica: 433 documents not a version, 432 comparisons removed, 201 recomputed between real texts).
PROCEDURAL_DOCUMENT_NOTE_PATTERN = re.compile(
    r"\A(?:"
    r"(?:house|senate) (?:minority )?amendments to (?:introduced|[a-z]-engrossed)"
    r"|minority report (?:to )?(?:introduced|[a-z]-engrossed)"
    r"|[a-z]+ amendment -[a-z]?[1-9]\d*"
    r")\Z",
    re.IGNORECASE,
)


# ── Reader choice (moved unchanged from openstates/fulltext/__init__.py's CONVERSION_FUNCTIONS, OPEN-554) ────────────


def readers():
    """Oregon's text reader per media type; replaces upstream's entry in `fulltext.CONVERSION_FUNCTIONS`."""
    # imported at call time: openstates.fulltext builds its reader table from this function
    from openstates.fulltext.common import extract_sometimes_numbered_pdf
    from openstates.fulltext.oregon import with_bold_markers, without_bracketed_text
    # OPEN-600: the words a bill deletes from current law, printed [italic and bracketed], are
    # left out (see fulltext/oregon.py).
    # OPEN-1045: the words a bill adds, printed in bold, are wrapped in ** (the markers are only added, and
    # `clean_text` takes them out again before two versions are compared).
    return {"application/pdf": with_bold_markers(without_bracketed_text(extract_sometimes_numbered_pdf))}


# ── Pre-diff cleaning (OPEN-1045 markers, OPEN-1047 Enrolled layout) ─────────────────────────────────────────────────


# Oregon's Enrolled PDFs have no margin line numbers, so the reader takes the plain `pdftotext -layout` path
# (fulltext/common.py `extract_sometimes_numbered_pdf`) and the stored text keeps what that prints: every line indented,
# the cover page (assembly line, "Enrolled", bill number, sponsors, "CHAPTER ....", "AN ACT"), a page footer ("Enrolled
# House Bill 4156 (HB 4156-A)   Page 3") and form feed after each page, and the signature block ("Passed by House ...",
# "Approved:", the clerk's, Speaker's, President's and Governor's lines). The text it is compared with, the previous
# version read through the numbered path, has none of these and wraps its lines at another place. A line diff therefore
# showed nearly every line as changed: Mac replica, 2026-11-29, 153 stored Enrolled comparisons, 94.7% of the words on
# changed lines were not added or removed words (OPEN-896 comment 23911 measured 94.5%; 149 of the 153 comparisons
# 50% or more noise).
#
# What it does, to both sides, on local copies only (the stored raw_text is never touched, no other state is):
#   1. drops the cover page (only when the text opens with the "<n>th OREGON LEGISLATIVE ASSEMBLY--" line: that line's
#      paragraph, the paragraph that starts "Enrolled", and a directly following "CHAPTER ...." and "AN ACT" paragraph),
#      and the printed title a document opens with ("A BILL FOR AN ACT", "CONCURRENT RESOLUTION", "JOINT RESOLUTION",
#      "JOINT MEMORIAL");
#   2. drops the signature block: from the first "Passed|Repassed|Adopted by House|Senate ..." line to the end, but only
#      when every line from there on is made of signature shapes (the dotted rules, "..M.., 2026", "Approved:", "Filed
#      in Office of Secretary of State:", the "<name>, <office>" lines, the page footer). One line of anything else
#      keeps the whole tail;
#   3. drops each page footer line and form feed wherever it stands;
#   4. strips each line's indentation and joins a wrapped line to the one before it, then puts one sentence on each
#      line (a break after a period, semicolon or colon, as Nebraska's cleaner does). A line starts a new paragraph (is
#      not joined) when it begins "SECTION <n>.", "NOTE:", "Be It Enacted/Resolved", "Whereas" or "Resolved,", or when
#      it begins with a subsection label "(1)", "(a)", "(A)", "(i)" and the line before it ends a sentence or list
#      item (a period, semicolon or colon, or "and"/"or"). A label after a line that does not end that way is a
#      reference that wrapped ("... under subsection" / "(3) of this section") and is joined. A line ending in a
#      hyphen is joined to the next without a space, and the hyphen goes too only on evidence that it is the printer's
#      syllable break: the word printed whole, without the hyphen, in one of the two texts of the comparison, or split
#      at two different places by the two (they wrap a word in different places), and never printed with the hyphen
#      (`_or_known_words`, `_or_drops_wrap_hyphen`). Otherwise it stays.
# Only a comparison with a plain-path printing (one that opens with the cover page) is cleaned: two numbered-path texts
# already wrap alike and reflowing them measured worse (`_clean_or_text`). Every kept letter stays in its place: the
# cleaned text, without white space and wrap hyphens, is a continuous run of the original's, with only the cover, the
# page footers and the signature block taken out (tests/test_open1047_or_cleaner.py checks this on the fixtures; the PR
# carries the check over every stored Oregon document that has a comparison).
_OR_ASSEMBLY_LINE = re.compile(r"\d+(?:st|nd|rd|th) OREGON LEGISLATIVE ASSEMBLY--.*")
# The words the numbered printings (Introduced, Engrossed) open with, which the cover page of an Enrolled printing says
# in its own lines instead (read on the 537 stored documents that have a comparison: "A BILL FOR AN ACT" opens 361,
# "CONCURRENT RESOLUTION" 10, "JOINT RESOLUTION" 2, "JOINT MEMORIAL" 1).
_OR_PRINTED_TITLE = re.compile(
    r"(?:A BILL FOR AN ACT|AN ACT|CONCURRENT RESOLUTION|JOINT RESOLUTION|JOINT MEMORIAL)\b\s*"
)
_OR_MEASURE_NAME = re.compile(
    r"(?:House|Senate) (?:Bill|Joint Resolution|Concurrent Resolution|Joint Memorial|Memorial|Resolution) \d+[A-Za-z]*"
)
_OR_CHAPTER_LINE = re.compile(r"CHAPTER \.+")
_OR_PAGE_FOOTER = re.compile(r"Enrolled .+ \([A-Z]+ \d+[A-Z]*-[A-Z0-9]+\)\s+Page \d+")
_OR_SIGNATURE_START = re.compile(r"(?:Passed|Repassed|Adopted) by (?:House|Senate)\b")
_OR_OFFICES = (
    r"(?:Chief Clerk of House|Speaker of House|President of Senate|Secretary of Senate|Governor|Secretary of State)"
)
_OR_SIGNATURE_SHAPES = tuple(
    re.compile(pattern)
    for pattern in (
        r"\.{5,}",  # a dotted signature rule
        r"\.*M\.,\.*,? ?\d{4}",  # the time line "........M.,........., 2026"
        r"(?:Passed|Repassed|Adopted) by (?:House|Senate) [A-Z][a-z]+ \d{1,2}, \d{4}",
        r"Approved:",
        r"Received by Governor:",
        r"Filed in Office of Secretary of State:",
        r"[^,]+, " + _OR_OFFICES,
    )
)
_OR_NEW_PARAGRAPH = re.compile(r"(?:SECTION \d+[A-Za-z]*\.|NOTE:|Be It (?:Enacted|Resolved)\b|Whereas\b|Resolved,)")
_OR_LABEL = re.compile(r"\((?:\d+|[a-z]{1,4}|[A-Z]{1,4})\)")
_OR_ITEM_END = re.compile(r"(?:[.;:]|\band|\bor)\Z")
_OR_SENTENCE_BREAK = re.compile(r"(?<=[.;:])\s+")


def _or_signature_line(line: str) -> bool:
    """True when every column of the line (cells separated by three or more spaces; two signature columns can share
    a printed line) is a signature shape or the page footer."""
    line = line.strip()
    if not line or _OR_PAGE_FOOTER.fullmatch(line):
        return True
    return all(
        any(shape.fullmatch(cell) for shape in _OR_SIGNATURE_SHAPES)
        for cell in re.split(r"\s{3,}", line)
        if cell
    )


def _or_is_cover_paragraph(lines: typing.List[str]) -> bool:
    """The paragraph that starts "Enrolled": the measure's name ("House Bill 4156") on its second line, then the
    sponsors (3 to 9 lines on the 153 stored Enrolled papers, at most 12 here), and no line that opens the body."""
    return (
        3 <= len(lines) <= 12
        and lines[0] == "Enrolled"
        and bool(_OR_MEASURE_NAME.fullmatch(lines[1]))
        and not any(_OR_NEW_PARAGRAPH.match(x) or x.startswith("Relating to") for x in lines[2:])
    )


def _or_cover_end(lines: typing.List[str]) -> int:
    """Index of the first line after the cover page, 0 when the text does not open with one."""
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or not _OR_ASSEMBLY_LINE.fullmatch(lines[i].strip()):
        return 0

    def paragraph(start: int) -> typing.Tuple[int, typing.List[str]]:
        j = start
        while j < len(lines) and not lines[j].strip():
            j += 1
        k = j
        while k < len(lines) and lines[k].strip():
            k += 1
        return k, [line.strip() for line in lines[j:k]]

    i, _ = paragraph(i)
    end, enrolled = paragraph(i)
    if not _or_is_cover_paragraph(enrolled):
        return 0
    while True:
        after, para = paragraph(end)
        if len(para) == 1 and (_OR_CHAPTER_LINE.fullmatch(para[0]) or para[0] == "AN ACT"):
            end = after
        else:
            return end


def _or_signature_start(lines: typing.List[str]) -> int:
    """Index of the first line of the signature block, len(lines) when there is none."""
    for i, line in enumerate(lines):
        if _OR_SIGNATURE_START.match(line.strip()) and all(_or_signature_line(x) for x in lines[i:]):
            return i
    return len(lines)


def _or_words(text: str) -> typing.Set[str]:
    """The words a text prints (letters, digits and inner hyphens; punctuation around a word taken off)."""
    return {w for w in (token.strip("\"'“”‘’()[].,;:") for token in text.split()) if w}


def _or_wrap_words(text: str) -> typing.Dict[str, typing.Set[int]]:
    """{word: where the text splits it at a line's end}: the word a hyphen at a line's end makes with the first word of
    the next line ("expen-" + "ditures" gives "expenditures": {4})."""
    lines = [x.split() for x in text.replace("\x0c", "\n").split("\n")]
    lines = [x for x in lines if x]
    splits: typing.Dict[str, typing.Set[int]] = {}
    for line, following in zip(lines, lines[1:]):
        head = line[-1].strip("\"'“”‘’([")
        tail = following[0].rstrip(".,;:)]\"'“”‘’")
        if head.endswith("-") and len(head) > 1 and tail:
            splits.setdefault(head[:-1] + tail, set()).add(len(head) - 1)
    return splits


def _or_known_words(text: str, other: str) -> typing.Set[str]:
    """The words either text prints whole, and the words the two split in different places at a line's end: a word
    that cannot be split at its own hyphen in two ways is the printer's syllable break, so the hyphen is not part of
    it (`_or_drops_wrap_hyphen`)."""
    splits: typing.Dict[str, typing.Set[int]] = {}
    for side in (_or_wrap_words(text), _or_wrap_words(other)):
        for word, places in side.items():
            splits.setdefault(word, set()).update(places)
    return _or_words(text) | _or_words(other) | {word for word, places in splits.items() if len(places) > 1}


def _or_drops_wrap_hyphen(before: str, line: str, known: typing.Set[str]) -> bool:
    """Whether the hyphen that ends `before` is the printer's syllable break ("expen-" / "ditures") and goes, or part of
    the word ("well-" / "being") and stays. It goes only on evidence: the word printed whole, without the hyphen, in
    one of the two texts of the comparison (the other printing wrapped it somewhere else), or split at two different
    places by the two (`_or_known_words`), and never with the hyphen. A word with no such evidence keeps its hyphen on both sides, which compares equal when both
    wrapped it alike."""
    head = re.search(r"[^\s\"'“”‘’(\[]*\Z", before[:-1]).group(0)
    tail = re.match(r"[^\s.,;:)\]\"'“”‘’]*", line).group(0)
    if not head or not tail:
        return False
    return head + tail in known and head + "-" + tail not in known


def _clean_or_side(text: str, known: typing.Set[str] = frozenset()) -> str:
    """`_clean_or_text` without its gate (see the block comment above): cover page, signature block and page footers
    dropped, then wrapped lines joined and one sentence put on each line. `known` is the words both sides of the
    comparison print (`_or_words`), which decide a hyphen at a line's end."""
    lines = text.replace("\x0c", "\n").split("\n")
    lines = lines[_or_cover_end(lines) :]
    lines = lines[: _or_signature_start(lines)]
    paragraphs: typing.List[str] = []
    first = True
    for line in lines:
        line = " ".join(line.split())
        if not line or _OR_PAGE_FOOTER.fullmatch(line):
            continue
        if first:
            first = False
            title = _OR_PRINTED_TITLE.match(line)
            line = line[title.end() :] if title else line
            if not line:
                continue
        starts_item = _OR_NEW_PARAGRAPH.match(line) or (
            _OR_LABEL.match(line) and (not paragraphs or _OR_ITEM_END.search(paragraphs[-1]))
        )
        if not paragraphs or starts_item:
            paragraphs.append(line)
        elif paragraphs[-1].endswith("-"):
            keep = "" if _or_drops_wrap_hyphen(paragraphs[-1], line, known) else "-"
            paragraphs[-1] = paragraphs[-1][:-1] + keep + line
        else:
            paragraphs[-1] += " " + line
    sentences = (part for paragraph in paragraphs for part in _OR_SENTENCE_BREAK.split(paragraph))
    return "\n".join(part for part in sentences if part)


def _clean_or_text(text: str, other: str = "") -> str:
    """One side's pre-diff cleaning, `other` being the text it is compared with. First the ** new-law markers come out
    (OPEN-1045; every other character is kept). Then (OPEN-1047) only a comparison with a printing from the plain
    `pdftotext -layout` path (one side opens with the cover page) is cleaned as the block comment above says; two
    numbered-path texts (Introduced, the Engrossed versions) already wrap alike, and reflowing them measured worse (86
    of 155 A-Engrossed comparisons got more changed words), so they stay as stored."""
    from openstates.fulltext.oregon import strip_bold_markers

    text, other = strip_bold_markers(text), strip_bold_markers(other)
    if not (_or_cover_end(text.split("\n")) or _or_cover_end(other.split("\n"))):
        return text
    return _clean_or_side(text, _or_known_words(text, other))


def clean_text(
    prior_text: str,
    raw_text: str,
    *,
    is_bill: bool,
    prior_media_type: typing.Optional[str],
    cur_media_type: str,
) -> typing.Tuple[str, str]:
    """Oregon's pre-diff cleaning of both sides (`text_extract.apply_prediff_cleaning`): the ** new-law markers
    come out, so versions compare on their words whether or not a marker was printed (an older stored text has
    none). Exactly one underscored cleaner is called (the manifest's `quality.diff_cleaner: clean_or_text`, read by
    ddp-open-states' check-jurisdiction-drift.py); OPEN-1047 extends `_clean_or_text`, it does not add a second."""
    return _clean_or_text(prior_text, raw_text), _clean_or_text(raw_text, prior_text)
