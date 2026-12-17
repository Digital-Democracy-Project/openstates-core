"""
Stored-text cleaner (rule C6 of PLAN-state-specific-handling; Ramon, 2026-12-17: "that's a problem with our archive step.
we should be storing clean text extracted from whichever document type (PDF, HTML, XML)").

Not a state: the leading underscore keeps it out of the per-state lookup. `clean_stored_text(text, state, media_type)`
is called from `text_extract._extract_text`, the one place the archiver, `reextract` and `refresh-extraction` all read a
document's text, so it reaches every path.

A state opts in by defining `STORED_TEXT_NOISE` in its own `ddp_states/<st>.py`:

    STORED_TEXT_NOISE = {
        "application/pdf": (StoredTextShape("page_footer", re.compile(r"Page \\d+ of \\d+"), ("page", "of")), ...),
    }

A shape is the EXACT form of one kind of debris, matched against the WHOLE line (spaces and tabs at either end allowed,
nothing else; a line that carries a form feed is never matched, so the page breaks stay). `words` are the letter-words
the shape's lines contain: the only words the cleaner is allowed to lose. A state with no `STORED_TEXT_NOISE` (or none for
the media type) gets its text back unchanged, the very same string.

THE WRITE-TIME GUARD. The cleaner only deletes whole lines. Before a cleaned text is used it is checked against the
original, and if ANY check fails the ORIGINAL text is returned (and counted and logged), never a half-cleaned one:
  (a) the cleaned lines are a subsequence of the original lines (so lines were only removed, in order);
  (b) every removed line matches a shape of the state AND has no letter or digit left once the shape is taken out;
  (c) no word of 2+ letters is lost except the shapes' own `words` (compared as multisets: the words of the original minus
      the words of the cleaned text must be a sub-multiset of the noise words);
  (d) idempotent: cleaning the cleaned text changes nothing;
  (e) a document in which EVERY line is debris is left as it is (cleaning would store an empty text).
"""

import collections
import logging
import re
import typing

logger = logging.getLogger(__name__)

# 2+ letter words, any alphabet (digits and the underscore are not letters).
_WORD = re.compile(r"[^\W\d_]{2,}")

# Counters for this process (the text step's run summaries can read them): documents cleaned (changed), documents
# whose clean step was refused (original kept), lines removed per shape name.
STATS: "collections.Counter[str]" = collections.Counter()


class StoredTextShape(typing.NamedTuple):
    name: str
    pattern: "re.Pattern[str]"  # matched with fullmatch against the line with its leading/trailing spaces and tabs removed
    words: typing.Tuple[str, ...]  # the letter-words (2+ letters) this shape's lines contain, lower case


def _words(text: str) -> "collections.Counter[str]":
    return collections.Counter(w.lower() for w in _WORD.findall(text))


def _shape_of(line: str, shapes: typing.Sequence[StoredTextShape]) -> typing.Optional[StoredTextShape]:
    # only spaces and tabs are trimmed, so a line carrying a form feed (a page break) or a carriage return never matches
    stripped = line.strip(" \t")
    for shape in shapes:
        if shape.pattern.fullmatch(stripped):
            return shape
    return None


def _is_subsequence(kept: typing.List[str], original: typing.List[str]) -> bool:
    it = iter(original)
    return all(any(k == o for o in it) for k in kept)


def _refusal(
    original: typing.List[str], kept: typing.List[str], removed: typing.List[str], shapes: typing.Sequence[StoredTextShape]
) -> typing.Optional[str]:
    """Why the cleaned lines `kept` may not replace `original` (None when every guard check holds). Checks (a) to (c)."""
    if not _is_subsequence(kept, original):
        return "not_subsequence"
    noise_words = {w for shape in shapes for w in shape.words}
    for line in removed:
        shape = _shape_of(line, shapes)
        if shape is None:
            return "removed_line_not_in_noise_list"
        if re.search(r"[^\W_]", shape.pattern.sub("", line.strip(" \t"), count=1)):
            return "removed_line_has_letter_or_digit_left"
    lost = _words("\n".join(original)) - _words("\n".join(kept))
    if any(w not in noise_words for w in lost):
        return "word_lost"
    return None


def clean_lines(text: str, shapes: typing.Sequence[StoredTextShape]) -> typing.Tuple[str, "collections.Counter[str]"]:
    """`text` without every whole line that is exactly one of `shapes` (no guard), and the lines removed per shape."""
    kept = []
    removed: "collections.Counter[str]" = collections.Counter()
    for line in text.split("\n"):
        shape = _shape_of(line, shapes)
        if shape is None:
            kept.append(line)
        else:
            removed[shape.name] += 1
    return "\n".join(kept), removed


def guarded_clean(
    text: str, shapes: typing.Sequence[StoredTextShape]
) -> typing.Tuple[str, "collections.Counter[str]", typing.Optional[str]]:
    """(text to store, lines removed per shape, refusal reason). On a refusal the text is the ORIGINAL and nothing is
    removed. Pure: no counters, no log (the proof script and the tests call this)."""
    cleaned, removed_counts = clean_lines(text, shapes)
    if cleaned == text:
        return text, collections.Counter(), None
    original = text.split("\n")
    if sum(removed_counts.values()) == len(original):
        # every line is debris (a PDF that read as footers only): no text is left to store, so the original stays
        return text, collections.Counter(), "would_empty_document"
    kept = cleaned.split("\n")
    # the removed lines, in order: what is left of `original` once `kept` is matched off greedily
    removed = []
    it = iter(kept)
    nxt = next(it, None)
    for line in original:
        if nxt is not None and line == nxt:
            nxt = next(it, None)
        else:
            removed.append(line)
    reason = _refusal(original, kept, removed, shapes)
    if reason is None:
        again, _ = clean_lines(cleaned, shapes)  # (d) idempotent
        if again != cleaned:
            reason = "not_idempotent"
    if reason is not None:
        return text, collections.Counter(), reason
    return cleaned, removed_counts, None


def noise_shapes(state: typing.Optional[str], media_type: str) -> typing.Sequence[StoredTextShape]:
    """The state's stored-text noise list for `media_type` (empty when it has none)."""
    if not state:
        return ()
    from openstates.ddp_states import state_rule

    table = state_rule(state, "STORED_TEXT_NOISE")
    if not table:
        return ()
    return table.get(media_type, ())  # type: ignore[attr-defined]


def clean_stored_text(text: str, state: typing.Optional[str], media_type: str, source: str = "") -> str:
    """The text to store for a document read by the state's reader: `text` itself when the state has no noise list for the
    media type or nothing on it matches; the cleaned text when the guard passes; the ORIGINAL (counted and logged) when
    any guard check fails."""
    shapes = noise_shapes(state, media_type)
    if not shapes or not text:
        return text
    result, removed, reason = guarded_clean(text, shapes)
    if reason is not None:
        STATS["clean_refused"] += 1
        logger.warning("stored-text clean refused (%s), original text kept: %s %s %s", reason, state, media_type, source)
        return text
    if removed:
        STATS["clean_applied"] += 1
        for name, n in removed.items():
            STATS[f"removed:{name}"] += n
    return result
