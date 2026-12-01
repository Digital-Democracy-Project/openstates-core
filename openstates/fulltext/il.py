"""OPEN-1139: Illinois's bill text (the legacy `.htm` printings in the General Assembly's file repository,
ftp.ilga.gov/Legislation/<ga>/<type>/<ga>00<bill>.htm), read as plain text with the legislature's change marks kept.

Illinois blocks automated clients on ilga.gov; the public file repository is the route (Ramon, 2026-12-01). Each
bill is one old-style page: a `<table class="xsl">` frame (with a stray `<pre>` that no parser needs) of one `<tr>`
per printed line, `<td class="number">` the margin line number and `<td class="xsl"><code>...</code>` the words,
hard-wrapped at about 60 columns. Read on two real printings (introduced HB 1, a new Act with no marks, and introduced
HB 5838, 2026-12-01): the legislature's own marks are `<u>` for new law and `<strike>` for law the bill removes, each
inside the row it applies to (a run that wraps has one element per row). Not everything on the page is the bill:

* the title block, a `<center>` ("104TH GENERAL ASSEMBLY / State of Illinois / 2025 and 2026 / HB5838") and the
  "A BILL FOR" `<center>`;
* the page furniture, a row of three cells under an empty margin number: the bill number, "- 17 -" and the drafting
  code ("LRB104 03394 BDA 13416 b"), once per printed page and once after the synopsis;
* the margin line numbers.

Everything else is read in page order: the "Introduced ..., by Rep. ..." line, "SYNOPSIS AS INTRODUCED:", the
statute cites, the synopsis paragraph (one line: its `<code>` pieces are one paragraph), then one line per printed row,
the indent a paragraph starts with kept as four spaces (a later cleaner can tell a paragraph start from a wrapped line).

Marks. Alabama's reader (OPEN-530) takes struck words out; Illinois keeps them, because the legislature prints them
and a summary of a bill that removes a section must not read as one that adds it (Ramon, ticket OPEN-1139). So the text
carries both, in two syntaxes that cannot be mistaken for each other:

* new law is wrapped in ``**`` (the syntax of Oregon's OPEN-1045 and Colorado's), one pair per printed row;
* deleted law is wrapped in ``~~``, one pair per printed row.

The marker pair sits around the words, never around the space beside them, and nothing else is added or changed: remove
every ``**`` and ``~~`` and the text is exactly what the page prints. `without_change_marks` (used by the state's
`clean_text`, ddp_states/il.py) returns the text as it reads once the bill is law: new words in, deleted words out.
Both are reserved: a page that prints a literal "**" or "~~" (marked or not; none of the two real pages does) raises, so
the stored text never holds a marker the cleaner would mistake for a change (pm-review, OPEN-1139).

A page with no numbered row is a layout this does not read: it raises, so the archive step fails loudly (as upstream's
element helpers and the other readers here do) instead of storing furniture as the bill.
"""

import re
import typing

from lxml import html

from .common import Metadata

NEW_MARK = "**"
DELETED_MARK = "~~"

_NEW, _DELETED = "new", "deleted"
_MARKS = {_NEW: NEW_MARK, _DELETED: DELETED_MARK}
_BREAKS = frozenset({"tr", "p", "br", "center", "table"})
_TITLE_BLOCK = re.compile(r"\d+(?:ST|ND|RD|TH) GENERAL ASSEMBLY\b")
_NOT_TEXT = frozenset({"head", "style", "title", "script"})
# one page-furniture row: empty margin number, empty spacer, a right-aligned drafting code
_FURNITURE_ROWS = '//tr[td[@class="number"][not(normalize-space())] and td[@class="junk"] and td[@align="right"]]'
_NUMBERED_ROWS = '//tr[td[@class="number"][normalize-space()]]'

Segment = typing.Tuple[str, typing.Optional[str]]


def _plain(text: str) -> str:
    return re.sub(r"[\r\n\t]+", " ", text).replace("\xa0", " ")


def _walk(el: typing.Any, kind: typing.Optional[str], lines: typing.List[typing.List[Segment]]) -> None:
    if not isinstance(el.tag, str) or el.tag in _NOT_TEXT or el.get("class") == "number":
        return
    if el.tag == "strike":
        kind = _DELETED
    elif el.tag == "u" and kind != _DELETED:
        kind = _NEW
    block = el.tag in _BREAKS
    if block:
        lines.append([])
    if el.text:
        lines[-1].append((_plain(el.text), kind))
    for child in el:
        _walk(child, kind, lines)
        if child.tail:
            lines[-1].append((_plain(child.tail), kind))
        if child.tag in _BREAKS:
            lines.append([])
    if block:
        lines.append([])


def _render(segments: typing.List[Segment]) -> str:
    merged: typing.List[Segment] = []
    for text, kind in segments:
        if merged and merged[-1][1] == kind:
            merged[-1] = (merged[-1][0] + text, kind)
        else:
            merged.append((text, kind))
    out = []
    for text, kind in merged:
        core = text.strip()
        if kind and core:
            lead, trail = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()) :]
            out.append(f"{lead}{_MARKS[kind]}{core}{_MARKS[kind]}{trail}")
        else:
            out.append(text)
    return "".join(out).rstrip()


def handle_illinois_html(data: bytes, metadata: Metadata) -> str:
    root = html.fromstring(data)
    if not root.xpath(_NUMBERED_ROWS):
        raise ValueError("no numbered bill-text row: not a layout the Illinois reader reads")
    for row in root.xpath(_FURNITURE_ROWS):
        row.drop_tree()
    for center in root.xpath("//center"):
        words = " ".join(center.text_content().split())
        if _TITLE_BLOCK.match(words) or words == "A BILL FOR":
            center.drop_tree()  # keeps the tail
    lines: typing.List[typing.List[Segment]] = [[]]
    _walk(root.find("body") if root.find("body") is not None else root, None, lines)
    plain = "\n".join("".join(text for text, _ in line) for line in lines)
    if NEW_MARK in plain or DELETED_MARK in plain:
        raise ValueError(f"the page prints a literal {NEW_MARK} or {DELETED_MARK}, which the change marks reserve")
    rendered = (_render(line) for line in lines)
    return "\n".join(line for line in rendered if line.strip())


_DELETED_SPAN = re.compile(re.escape(DELETED_MARK) + r"[^\n]*?" + re.escape(DELETED_MARK))


def without_change_marks(text: str) -> str:
    """The text as it reads once the bill is law: deleted words (and their marks) out, the ``**`` marks out, a line
    left empty dropped, the spaces either side of a removed span made one. The indent a line starts with is kept."""
    lines = []
    for line in text.split("\n"):
        had_deleted = DELETED_MARK in line
        if had_deleted:
            line = _DELETED_SPAN.sub("", line)
            indent = line[: len(line) - len(line.lstrip(" "))]
            line = indent + re.sub(r" {2,}", " ", line.lstrip(" "))
        line = line.replace(NEW_MARK, "").rstrip()
        if line.strip() or not had_deleted:
            lines.append(line)
    return "\n".join(lines)
