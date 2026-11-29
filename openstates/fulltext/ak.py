"""OPEN-979: Alaska's bill text (the BASIS HTML page), read without margin numbers or struck-out words.

Alaska's version page (`https://www.akleg.gov/basis/Bill/Text/34?Hsid=HB0003A`) holds the whole bill in one
`<div id="draftOverlay"><pre>`: every printed line starts with its two-digit line number (restarting at each
page), and the page's own marks for a change are the legislature's drafting marks: new words bold and
underlined (`<B><U>`), and the words a bill takes out of current law in square brackets, in capitals,
still inline ("convened in a municipality other than the Municipality of Anchorage [CAPITAL CITY] or a").
Upstream's reader (`extractor_for_element_by_id("draftOverlay")`) kept all of it, so a version read with its
line numbers (and, when a bracketed run wrapped, a line number inside the run: "IF THE DEPARTMENT IS 01 UNA...")
and with every struck word beside the inserted ones.

Each version also links a PDF (`/PDF/<session>/Bills/<bill>.PDF`). The HTML page is the source (Alaska is read from
HTML only, like Arizona, Hawaii and Maine) and the PDF stays unread: the page is the whole bill (the sections run
without a gap in all 29), and both of the PDF requests tried on 2026-11-29 were
answered by the site with Cloudflare's 526 (origin certificate), so no Alaska PDF was read to compare with.

Measured on 29 live versions of the 34th Legislature (2026-11-29; House and Senate bills, a joint and a
concurrent resolution, originals, committee substitutes and enrolled): all 29 pages carry the single
draftOverlay; the bracket marks are balanced in every one (94 spans, all deleted words; 4 hold lower-case
only inside a statute cite such as "AS 14.40.150(c)"); no page holds a `<s>`, `<strike>`, `<del>` or an
"[DELETED TEXT" marker.

The margin number is the span `class="unselectable"` on most lines, but a line the page prints without the span (the
bill's first line after the heading "01", or an enrolled bill's "00Enrolled ...") has it as bare text, so the
number is taken off the text of every line, not by removing the span. A line is `NN` and one optional space,
then the text, and only that is removed: a printed line that itself starts with digits ("05 12 months") keeps
them. The deleted words are then taken out as Oregon's are (`fulltext/oregon.drop_bracketed`): a span can run over
line breaks, the spacing either side is tidied, and a line left empty is dropped. Text that remains is stripped
of its layout padding (the page pads every line with spaces to the same width).
"""

import re

from lxml import html

from .common import Metadata
from .oregon import drop_bracketed

_OVERLAY = './/div[@id="draftOverlay"]'
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_MARGIN_NUMBER = re.compile(r"\d\d ?")


def _without_margin_number(line: str) -> str:
    match = _MARGIN_NUMBER.match(line)
    return line[match.end():] if match else line


def handle_alaska_html(data: bytes, metadata: Metadata) -> str:
    matching_elements = html.fromstring(data).xpath(_OVERLAY)
    # As upstream's helper: exit non-zero if the page's layout is not the one this reads.
    assert len(matching_elements) == 1, f"{len(matching_elements)} matches for {_OVERLAY}"
    [overlay] = matching_elements
    lines = [_without_margin_number(line) for line in _LINE_BREAK.split(overlay.text_content())]
    text = drop_bracketed("\n".join(lines))
    return "\n".join(line.strip() for line in text.split("\n") if line.strip())
