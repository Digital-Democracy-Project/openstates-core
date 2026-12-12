"""OPEN-1645: Michigan's bill text (HTML label), for the three kinds of file legislature.mi.gov stores under it.

Michigan's `text/html` documents are not all Word exports, and the label is not always the truth:

* A Word export (most pages) keeps the text in `<div class="WordSection1">`, which is what this reader has always
  taken, and still does, so those rows read exactly as before.
* A Senate Enrolled Resolution is often a PDF-to-HTML export (styles `s1`, `s2`, ...) or an InDesign one (`Normal`,
  `Offeredby`, ...): the whole resolution is the page's `<body>`, with no `WordSection1`. 107 of Michigan's documents
  were stored with no text for that. The body is read, one line per paragraph (`<p>`, `<h1>` to `<h3>`; the script and style are not paragraphs), but only on a page that has no
  `<nav>`: the site's own pages (68 "Substitute" rows hold the Committee Bill Records page, 133,345 bytes of menus and
  links, saved by the scraper in place of the bill text) always have one, and their text is not a bill's.
* A "Substitute" the scraper labelled `text/html` can be a real PDF (89 of them, source link `.../GetObject?objectName=
  ....pdf`). The reader chosen by the label read PDF bytes as HTML. A file that starts with `%PDF-` is read by the
  PDF reader whatever its label.

A page that is none of these is still an error.
"""

from lxml import html

from .common import Metadata, extract_sometimes_numbered_pdf, extractor_for_element_by_xpath
from .utils import clean

_read_word_export = extractor_for_element_by_xpath('.//*[@class="WordSection1"]')


def handle_michigan_html(data: bytes, metadata: Metadata) -> str:
    if data.startswith(b"%PDF-"):
        return extract_sometimes_numbered_pdf(data, metadata)
    page = html.fromstring(data)
    if page.xpath('.//*[@class="WordSection1"]'):
        return _read_word_export(data, metadata)
    if page.xpath("//nav"):
        raise ValueError("a Michigan site page (it has a nav), not a document")
    paragraphs = page.xpath("//body//*[self::p or self::h1 or self::h2 or self::h3][not(ancestor::p)]")
    # one line per paragraph: the plain text_content() of the body would fuse "MICHIGAN SENATE" and "Senate Resolution
    # No. 13" into one run of letters, and a line per inline run would split an InDesign drop cap ("W" + "HEREAS")
    lines = (" ".join(paragraph.text_content().split()) for paragraph in paragraphs)
    text = clean("\n".join(line for line in lines if line))
    if not text:
        return _read_word_export(data, metadata)  # neither layout: the error this reader has always raised
    return text
