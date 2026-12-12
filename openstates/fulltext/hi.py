"""OPEN-1647: Hawaii's bill text (HTML), read from whichever Word section holds it.

capitol.hawaii.gov serves each version as a Word export whose text sits in `<div class="Section2">` or `<div
class="WordSection2">` (the section after the cover); upstream's reader takes that one division. Some pages put it
elsewhere, and 33 of Hawaii's 10,778 stored documents had no text for it:

* 30 floor-amendment templates have a single section, `WordSection1`: no `Section2` at all.
* 1 page (SB 3, Senate Draft 1) has `WordSection1` to `WordSection4` with a blank `WordSection2` (a section break);
  the bill is in sections 3 and 4.
* 2 Governor's Package pages say "Only the PDF version of this document is available at this time" and have no
  Word sections: no text exists, so they stay errors.

This reader reads the usual division first, exactly as before. Only when the page has none, or it holds nothing but
blanks, does it read every top-level Word section in order. More than one `Section2`, as before, is an error: the page
changed and the reader needs a look.
"""

from lxml import html

from .common import Metadata
from .utils import clean

_USUAL_SECTION = './/*[@class="Section2"] | .//*[@class="WordSection2"]'
_ANY_SECTION = '//body/div[starts-with(@class, "WordSection")]'


def handle_hawaii_html(data: bytes, metadata: Metadata) -> str:
    page = html.fromstring(data)
    usual = page.xpath(_USUAL_SECTION)
    # as upstream's reader: more than one match means the page changed and the reader needs a look
    assert len(usual) <= 1, f"{len(usual)} matches for {_USUAL_SECTION}"
    if usual:
        text = clean(usual[0].text_content())
        if text.strip():
            return text
    return clean("\n".join(section.text_content() for section in page.xpath(_ANY_SECTION)))
