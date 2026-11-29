"""OPEN-988: South Dakota's bill text (PDF), read without its struck-out words or its page furniture.

South Dakota publishes each version as a PDF from mylrc.sdlegislature.gov; the `text/html` link beside the first
version is the legislature's bill viewer, a script-driven page that is "Loading..." until a browser runs it (no text
in the saved page), and every later version (an amendment such as "1A", "Senate Engrossed") has the PDF only.

The PDF marks changes to existing law as the paper's own key says ("Underscores indicate new language. Overstrikes
indicate deleted language."): deleted words are struck by a thin drawn rule, not a font effect, so pdftotext kept
them beside the new ones. Measured 2026-11-29 on 53 real PDFs (2026 and 2023 sessions; introduced, amended, engrossed
and enrolled bills and an amendment paper; a concurrent resolution and a joint resolution): the rule crossing a
character sits at 0.6 of the span's height for a strike and at 0.9 or -0.1 (the underline of the line above) for an
underline, nothing between 0.1 and 0.5, so Alabama's reader (fulltext/al.py, window 0.35 to 0.7) takes the struck
words out unchanged.

Page furniture, per page: a header ("26.38.11  101st Legislative Session  5": the paper's code, the session, the
page count, or on a resolution its number) and a footer ("26.38.11  2  5": the code, the page, the page count), an
enrolled bill's "SB5 ENROLLED" footer, the key above, and "2026 South Dakota Legislature". A printed bill, an
amendment and an engrossed bill number their lines 1 to 25 down the margin and an enrolled bill does not, which
`extract_sometimes_numbered_pdf` already tells apart; it drops the margin numbers and, with them, most of the
furniture. The lines it leaves are dropped here.
"""

import re

from .al import read_without_struck_text
from .common import Metadata, extract_sometimes_numbered_pdf

# Whole lines only, as printed. The code is the paper's number ("26.38.11") or, on an amendment, its name ("7A").
_CODE = r"(?:\d+\.\d+\.\d+|\d+[A-Z])"
_FURNITURE = re.compile(
    rf"\s*(?:"
    rf"{_CODE}\s+\d+(?:st|nd|rd|th) Legislative Session\s+\S+"
    rf"|{_CODE}\s+\d+\s+\S+"
    rf"|[A-Z]+\d+ ENROLLED"
    rf"|(?:\d{{4}} )?South Dakota Legislature"
    rf"|Underscores indicate new language\."
    rf"|(?:Overstrikes )?indicate deleted language\."
    rf")\s*"
)


def _without_furniture(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if not _FURNITURE.fullmatch(line))


_read = read_without_struck_text(extract_sometimes_numbered_pdf)


def handle_south_dakota_pdf(data: bytes, metadata: Metadata) -> str:
    return _without_furniture(_read(data, metadata))
