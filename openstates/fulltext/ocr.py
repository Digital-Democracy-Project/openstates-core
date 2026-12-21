"""
OPEN-1642: reading the letters off a scanned (image-only) PDF with local Tesseract.

A scan has no text layer, so `pdftotext` finds nothing (Colorado's "Signed Act" PDFs, saved from a copier: 273 files,
2,484 pages, measured 2026-12-12). This module is the one place that reads such a PDF: `pdftoppm` draws each page as a
300 dpi grey picture and `tesseract` (English, one uniform block of text per page) reads it. Both programs are run as
subprocesses, as `pdftotext` is (utils.pdfdata_to_text); neither is a Python dependency.

It is used only from the text step (`cli/text_extract.py`), only for a state that opts in with
`OCR_IMAGE_ONLY_PDF = True` in its `ddp_states/<st>.py`, and only when the PDF's own text is next to nothing
(`is_image_only`). The text it returns is search-grade, not legal-grade (measured on five Colorado scans: 89 to 99% of
the words of the same law's text-layer version found in order; signatures and a degraded page read as garbage), so
the caller marks the stored row `ocr_applied` with `ocr_version()` and never lets it take or give a comparison.
"""

import contextlib
import glob
import os
import re
import subprocess
import tempfile
import typing

# A page with fewer non-blank characters than this in its own text layer counts as a picture (a stamp or a bar code
# can leave a few characters; real law text has many hundreds per page). Colorado's 273 scans hold 0 to 70 characters
# in total over 3 to 70 pages each.
MIN_TEXT_CHARS_PER_PAGE = 25

# No Colorado Signed Act is longer than 70 pages; a PDF past this is left unread rather than tying up the task.
MAX_PAGES = 200

DPI = "300"
LANGUAGE = "eng"
PAGE_SEGMENTATION_MODE = "6"  # one uniform block of text per page: measured best on the signed acts' full pages
TESSERACT_TIMEOUT_SECONDS = 120  # per page; a page takes about 2 seconds

# OPEN-1783: a per-page limit for ONE run (`os-text-extract reextract --ocr-page-timeout`), set by
# `page_timeout_override` and put back when its block ends; None = TESSERACT_TIMEOUT_SECONDS, as always.
_page_timeout_override: typing.Optional[int] = None

_version_cache: typing.Optional[str] = None


class OcrPageTimeout(subprocess.TimeoutExpired):
    """A page took longer than the per-page limit. Still a `subprocess.TimeoutExpired` (what callers already expect);
    its text names the page instead of the command line."""

    def __init__(self, cmd: typing.Any, timeout: float, page: int, pages: int):
        super().__init__(cmd, timeout)
        self.page = page
        self.pages = pages

    def __str__(self) -> str:
        return f"tesseract timed out after {self.timeout:g} seconds on page {self.page} of {self.pages}"


@contextlib.contextmanager
def page_timeout_override(seconds: typing.Optional[int]) -> typing.Iterator[None]:
    """For the length of the block, every Tesseract page may take `seconds` (None: no change). The previous value is
    restored on the way out, also after an exception, so nothing else in the process is affected."""
    global _page_timeout_override
    previous = _page_timeout_override
    if seconds is not None:
        _page_timeout_override = seconds
    try:
        yield
    finally:
        _page_timeout_override = previous


def page_timeout_seconds() -> int:
    return _page_timeout_override if _page_timeout_override is not None else TESSERACT_TIMEOUT_SECONDS


def _run(args: typing.List[str], **kwargs: typing.Any) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=True, **kwargs)
    except OSError as e:
        raise EnvironmentError(f"error running {args[0]}, missing executable? [{e}]")


def _stderr(done: subprocess.CompletedProcess) -> str:
    return (done.stderr or b"").decode("utf8", "ignore").strip()[:200]


def _page_number(path: str) -> int:
    """The page a `pdftoppm` file holds ("page-07.png" is 7), so pages sort as numbers, never as text."""
    return int(re.search(r"-(\d+)\.png$", path).group(1))  # type: ignore[union-attr]


def tesseract_version() -> str:
    """The installed Tesseract's version, e.g. "5.3.0" (from `tesseract --version`'s first line)."""
    global _version_cache
    if _version_cache is None:
        out = _run(["tesseract", "--version"], text=True)
        # tesseract 5.3.0 prints "tesseract 5.3.0" first; older ones print it on stderr
        match = re.search(r"tesseract\s+(\S+)", out.stdout + out.stderr)
        _version_cache = match.group(1) if match else "unknown"
    return _version_cache


def ocr_version() -> str:
    """What is stored in `BillVersionDocument.ocr_version`: the engine and every setting that changes its answer."""
    return f"tesseract {tesseract_version()} {LANGUAGE} {DPI}dpi psm{PAGE_SEGMENTATION_MODE}"


def pdf_page_count(data: bytes) -> int:
    """Pages in the PDF (`pdfinfo`), 0 when it cannot be read."""
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmpf:
        tmpf.write(data)
        tmpf.flush()
        out = _run(["pdfinfo", tmpf.name], text=True, errors="ignore")
    match = re.search(r"^Pages:\s+(\d+)", out.stdout, flags=re.MULTILINE)
    return int(match.group(1)) if match else 0


def is_image_only(text: str, data: bytes) -> bool:
    """True when `text`, what the normal reader got from the PDF `data`, is too little to be the document's words:
    fewer than MIN_TEXT_CHARS_PER_PAGE non-blank characters per page."""
    pages = pdf_page_count(data)
    if pages == 0:
        return False
    return len(re.sub(r"\s", "", text or "")) < MIN_TEXT_CHARS_PER_PAGE * pages


def ocr_pdf(data: bytes) -> str:
    """The text Tesseract reads off every page of the PDF `data`, pages in order, one blank line between pages.
    Empty when the PDF has no pages or is longer than MAX_PAGES. Anything that goes wrong raises (a missing program:
    EnvironmentError, as `pdfdata_to_text` does; a program that exits non-zero: RuntimeError; a page that takes over
    the per-page limit, TESSERACT_TIMEOUT_SECONDS unless `page_timeout_override` is active: OcrPageTimeout, a
    subprocess.TimeoutExpired), so a failure is never mistaken for a document with no text
    and never stores or overwrites with a partial one: the callers treat an exception as a failed extraction."""
    if not 0 < pdf_page_count(data) <= MAX_PAGES:
        return ""
    with tempfile.TemporaryDirectory() as workdir:
        pdf_path = os.path.join(workdir, "in.pdf")
        with open(pdf_path, "wb") as f:
            f.write(data)
        rendered = _run(
            ["pdftoppm", "-r", DPI, "-gray", "-png", pdf_path, os.path.join(workdir, "page")]
        )
        if rendered.returncode != 0:
            raise RuntimeError(f"pdftoppm failed (exit {rendered.returncode}): {_stderr(rendered)}")
        pages = []
        images = sorted(glob.glob(os.path.join(workdir, "page-*.png")), key=_page_number)
        limit = page_timeout_seconds()
        for image in images:
            try:
                read = _run(
                    ["tesseract", image, "stdout", "-l", LANGUAGE, "--psm", PAGE_SEGMENTATION_MODE],
                    timeout=limit,
                )
            except subprocess.TimeoutExpired as e:
                raise OcrPageTimeout(e.cmd, limit, _page_number(image), len(images)) from None
            if read.returncode != 0:
                # no partial text: one failed page fails the whole document, so a caller never stores or overwrites
                # with a document that is missing pages (a timeout raises subprocess.TimeoutExpired the same way)
                raise RuntimeError(f"tesseract failed on {os.path.basename(image)} (exit {read.returncode}): {_stderr(read)}")
            pages.append(read.stdout.decode("utf8", "ignore"))
    return "\n".join(pages)
