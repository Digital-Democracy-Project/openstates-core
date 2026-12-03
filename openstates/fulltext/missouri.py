"""OPEN-1203: Missouri's bill text, with the words a bill ADDS to current law marked.

Missouri prints a change to current law with the added words in a bold face and the deleted words inside bold
[brackets] (the House's own legend: "Matter in bold-face type in the above bill is proposed language. Matter enclosed
in bold-faced brackets [thus] ... is not enacted"). The stored text keeps the brackets, so the deleted words show, but
nothing marked the added words: LegBot read a whole amended section as the bill's new effect. Measured on the real
PDFs (OPEN-1203, comment 26644): the added words are set in TimesNewRomanPS-BoldMT (House) or CourierNewPS-BoldMT
(Senate), ordinary body text is never bold, and there is no underline.

The new words are wrapped in **double asterisks** (Ramon, 2026-11-30, OPEN-896: one syntax with Oregon and Colorado;
deleted law stays as the brackets the text already has). `with_bold_markers` runs after Missouri's own reader
(`ddp_states/mo.py` `extract_mo_pdf`) on the text it returns, and only INSERTS the two-character marker, at word
boundaries: stripping every "**" gives back exactly the text the reader gave before (`strip_bold_markers`; Missouri's
`clean_text` does it before two versions are compared, so versions compare on their words). A document that already
holds a literal "**" is left unmarked.

Which words are bold is read from the PDF's drawing trace (PyMuPDF `Page.get_texttrace`), not from `get_text`: the
House PDFs carry hidden accessibility text ("Added Text, ... added end,", "New paragraph: (6),", "[Deleted Label: ")
that `get_text` returns in place of the visible words, repeated on every line of a block, while the trace holds the
glyphs that are drawn. A word is new law when every character of it except the brackets is in a bold face at the
body size (12pt): so the title block (26/15/14.5/11pt), the explanation line (10 and 11.5pt) and the bold brackets are
never marked, the Senate's bold "SCS SB 1142" page header and its bold explanation line (printed above and below
the body, also 12pt) are skipped by position, and a deleted word, which is printed upright inside the bold brackets,
stays plain. The PDF's words are lined up with the
text's words in order and a marker goes only around a word that lines up; a word the text does not hold is left
unmarked, never added. A marker runs over a line break only when the next line starts flush left (a paragraph's
first line is indented, in both chambers), so a marker does not span two paragraphs.
"""

import bisect
import re
import unicodedata

import fitz  # PyMuPDF

from .common import ExtractorFunc, Metadata

MARK = "**"
_MARGIN_X = 85  # the margin line numbers print left of this (the text starts at 90 in the House, 94 in the Senate)
_BODY_SIZE = 12  # the body is 12pt; the title block, the explanation line and the cover are other sizes
_HEADER_Y = 40  # the Senate's page header ("SCS SB 1142") prints above this; the body starts below it
_FOOTER_MARGIN = 60  # the Senate's explanation line prints in bold at body size in the last 60pt of the page
_BRACKETS = "[]"
_GAP = 2.0  # points between two drawn pieces that make them two words (a bracket set hard against a word has none)


def strip_bold_markers(text: str) -> str:
    """`text` without the ** markers `with_bold_markers` put in."""
    return text.replace(MARK, "")


def _norm(word: str) -> str:
    return unicodedata.normalize("NFKC", word)


def _pdf_words(data: bytes) -> list:
    """The PDF's words in reading order, as (word, is_new_law, starts_line, flush_left, line_id)."""
    words = []
    line_id = 0
    for page in fitz.open(stream=data, filetype="pdf"):
        footer_y = page.rect.height - _FOOTER_MARGIN
        rows = []  # (baseline, x0, chars): chars = (char, x0, x1, bold)
        for item in page.get_texttrace():
            if not item["chars"]:
                continue
            bold = (
                "Bold" in item["font"]
                and round(item["size"]) == _BODY_SIZE
                and _HEADER_Y <= item["bbox"][1] < footer_y
            )
            chars = [(chr(c[0]), c[3][0], c[3][2], bold) for c in item["chars"]]
            rows.append((round(item["chars"][0][2][1]), item["bbox"][0], chars))
        rows.sort(key=lambda r: (r[0], r[1]))
        # one visual line = items whose baselines are within 2pt
        lines, current, base = [], [], None
        for row in rows:
            if base is None or abs(row[0] - base) > 2:
                if current:
                    lines.append(current)
                current, base = [], row[0]
            current.append(row)
        if current:
            lines.append(current)
        page_lines = []
        for line in lines:
            tokens, token, prev_x1 = [], [], None
            for _, _, chars in line:
                for c, x0, x1, bold in chars:
                    # a space is a character, or only a gap between two drawn pieces (the table in HB 2637 prints
                    # "Valuation" and "Amount" with no space character); a bracket set hard against a word has none
                    if c.isspace() or (token and prev_x1 is not None and x0 - prev_x1 > _GAP):
                        if token:
                            tokens.append(token)
                            token = []
                    if not c.isspace():
                        token.append((c, bold, x0))
                    prev_x1 = x1
            if token:
                tokens.append(token)
            # a margin line number
            tokens = [t for t in tokens if not (t[0][2] < _MARGIN_X and all(c.isdigit() for c, *_ in t))]
            page_lines.append(tokens)
        firsts = [tokens[0][0][2] for tokens in page_lines if tokens]
        margin = min(firsts) if firsts else 0
        for tokens in page_lines:
            line_id += 1
            flush = bool(tokens) and tokens[0][0][2] <= margin + 3
            for i, token in enumerate(tokens):
                letters = [bold for c, bold, _ in token if c not in _BRACKETS]
                new_law = bool(letters) and all(letters)
                words.append((_norm("".join(c for c, *_ in token)), new_law, i == 0, flush, line_id))
    return words


_ANCHOR = 3  # words that must agree to line the two word lists up again after a difference
_NEAR = 40  # how far into the text's words to look for that
_FAR = 4000  # how far into the PDF's words


def _align(pdf: list, text: list) -> list:
    """Pairs (pdf word index, text word index) of equal words, in order. The two lists are the same document, so
    they agree almost everywhere: walk both together, and where they differ (a header the text lacks, a space added)
    skip ahead to the nearest place where `_ANCHOR` words agree again. Same walk as Oregon's (fulltext/oregon.py,
    OPEN-1045): not difflib, whose longest-block search lines up the wrong copy of a section a bill prints twice."""
    grams = {}
    for i in range(len(pdf) - _ANCHOR + 1):
        grams.setdefault(tuple(pdf[i:i + _ANCHOR]), []).append(i)
    pairs, i, j = [], 0, 0
    while i < len(pdf) and j < len(text):
        if pdf[i] == text[j]:
            pairs.append((i, j))
            i += 1
            j += 1
            continue
        best = None
        for b in range(0, min(_NEAR, len(text) - j - _ANCHOR + 1)):
            starts = grams.get(tuple(text[j + b:j + b + _ANCHOR]), ())
            k = bisect.bisect_left(starts, i)
            if k < len(starts) and starts[k] - i <= _FAR:
                cost = (starts[k] - i) + b
                if best is None or cost < best[0]:
                    best = (cost, starts[k], j + b)
        if best is None:
            i += 1  # nothing to line up with: drop this PDF word
        else:
            i, j = best[1], best[2]
    return pairs


def new_law_runs(text: str, data: bytes) -> tuple:
    """(found, runs, unplaced): `found` is the (start, end) of each word of `text`; `runs` the [first, last] word
    indexes of each run of new-law words; `unplaced` how many bold body words of the PDF could not be lined up with a
    word of `text`."""
    found = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    pdf = _pdf_words(data)
    if not any(w[1] for w in pdf):
        return found, [], 0
    new_law = {}  # word index in `text` -> the PDF word it matched
    for a, b in _align([w[0] for w in pdf], [_norm(text[x:y]) for x, y in found]):
        if pdf[a][1]:
            new_law[b] = pdf[a]
    unplaced = sum(1 for w in pdf if w[1]) - len(new_law)
    runs = []
    for k in sorted(new_law):
        if runs and runs[-1][1] == k - 1:
            gap = text[found[k - 1][1]:found[k][0]]
            same_line = new_law[k][4] == new_law[k - 1][4]
            # over a line break only inside one paragraph: a single "\n", and the next line starts flush left
            if (same_line and gap.strip() == "") or (
                gap.strip() == "" and gap.count("\n") == 1 and new_law[k][2] and new_law[k][3]
            ):
                runs[-1][1] = k
                continue
        runs.append([k, k])
    return found, runs, unplaced


def bold_marked(text: str, data: bytes) -> str:
    """`text` (the reader's text of the PDF `data`) with each run of new-law words wrapped in **. Only the markers
    are added; a text that already holds a literal "**" is returned as it is."""
    if MARK in text:
        return text
    found, runs, _ = new_law_runs(text, data)
    out, pos = [], 0
    for first, last in runs:
        out.append(text[pos:found[first][0]])
        out.append(MARK + text[found[first][0]:found[last][1]] + MARK)
        pos = found[last][1]
    out.append(text[pos:])
    return "".join(out)


def with_bold_markers(extract: ExtractorFunc) -> ExtractorFunc:
    """`extract`, with the new law the PDF prints in bold wrapped in ** markers."""

    def read(data: bytes, metadata: Metadata) -> str:
        return bold_marked(extract(data, metadata), data)

    read.__wrapped__ = extract  # type: ignore[attr-defined]
    return read
