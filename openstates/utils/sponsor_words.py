"""OPEN-1791: the legislature's own sponsorship word -> the two standard classifications, `primary` and `cosponsor`.

California, Indiana, Colorado and Nevada store `author`, `coauthor`, `principal coauthor` and `sponsor`, so a reader that counts
`primary` / `cosponsor` (a legislator's sponsored-bills list, a role filter) finds nothing for them. ONE generic map, applied to
every state's sponsorships when the importer prepares them (`BillImporter.prepare_for_db`), and by the database tool
`fix-sponsor-words.py` (ddp-open-states) to the rows already stored: `normalize_sponsorship` is the single rule, imported by both.

The rule, for a row's (word, primary flag):
  * `primary` and `cosponsor` exactly: unchanged (every state that already stores the standard words is bit-for-bit untouched).
  * a word that says a co-author (`coauthor`, `principal coauthor`, `co-author`, `co-sponsor`, ...): `cosponsor`, and the
    flag `false` (the word decides it).
  * any OTHER word (`author`, `sponsor`, `primary sponsor`, ...): by the row's own flag (true -> `primary`, false ->
    `cosponsor`; California stores 645 `author` rows with primary = false: not the bill's author); the flag is left as it is.
The original word is not lost: the importer records it, for the rows it changed, in the bill's extras (ORIGINAL_WORDS_KEY).
"""
import re
from typing import Optional, Tuple

STANDARD = ("primary", "cosponsor")
# co-author words, lower-cased, hyphens/underscores/runs of spaces folded to one space (see _fold)
COSPONSOR_WORDS = frozenset({
    "coauthor", "co author", "principal coauthor", "principal co author", "co sponsor", "joint author", "joint sponsor",
})
# the bill extras key holding [{"name": ..., "word": ...}] for the sponsorship rows whose word was changed
ORIGINAL_WORDS_KEY = "ddp_sponsor_original_words"


def _fold(word: str) -> str:
    return re.sub(r"[\s_-]+", " ", word.strip().lower())


def normalize_sponsorship(classification: Optional[str], primary: Optional[bool]) -> Tuple[Optional[str], Optional[bool]]:
    """(classification, primary) as stored -> (classification, primary) to store. See the module docstring."""
    if classification in STANDARD:
        return classification, primary
    if _fold(classification or "") in COSPONSOR_WORDS:
        return "cosponsor", False
    # `author`, `sponsor`, `primary sponsor` ... and any other word: by the row's own flag
    return ("primary" if primary else "cosponsor"), primary
