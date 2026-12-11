"""
Indiana-specific CookieProvider instance (OPEN-1567). HELD: nothing here is proven from a cloud host.

Background: the archive reaches iga.in.gov today with the browser-client profile "in-iga"
(OPEN-1524, resilience_profiles.py). The OPEN-1566 pilot showed that a real browser on the Mac, at a
human pace of one request every 15 seconds, gets the bill PDFs. Ramon's decision (12-12): try the
Michigan-style hand-off, as Kansas did (ks_cookies.py): a person mints the cookies in a real browser
on the Mac, they are published to the shared scraper-memory store, and the cloud archive loads them.

Differences from the other providers:
- Indiana's cookie names are NOT known, so `cookie_names=()` replays every unexpired cookie in the
  published file, together with the User-Agent that minted them (`_meta.user_agent`, OPEN-23).
- `published_only=True`: this provider never starts a browser and never deletes the file. The archive
  uses the cookie route for iga.in.gov ONLY when a usable file is present in CACHE_DIR (see
  `_fetch_bytes` in openstates/cli/text_extract.py); with no file it keeps using "in-iga" unchanged.

Honest risk: Kansas copied this exact pattern and its site still answered the cloud with a block even
with the minted cookie and matching identity. Indiana's cloud shell may differ by something other than
the cookie (TLS fingerprint, headers, a per-request JavaScript challenge, the cloud address). Nothing
here tries to defeat a challenge: no solving, no stealth or evasion flags, no retry.
"""
import os
import time
import typing

from openstates import settings
from .cookie_provider import CookieProvider

IN_HOME_URL = "https://iga.in.gov/"
# One ordinary bill PDF, opened the way a person would.
IN_SAMPLE_PDF_URL = "https://iga.in.gov/pdf-documents/124/2026/house/bills/HB1001/HB1001.01.INTR.pdf"

IN_COOKIE_PROVIDER = CookieProvider(
    name="in",
    warm_up_url=IN_HOME_URL,
    cookie_names=(),
    cache_path=os.path.join(settings.CACHE_DIR, "in_waf_cookies.json"),
    published_only=True,
)


def mint_in_cookies(
    pause_seconds: float = 15.0,
    sleep: typing.Callable[[float], None] = time.sleep,
) -> typing.Tuple[typing.List[dict], str]:
    """Mint recipe, run BY A PERSON on a Mac with a real, visible browser (never in a cloud run, never
    from a test): open the home page, pause, open one ordinary bill PDF address, pause, then return
    (every cookie the context holds, navigator.userAgent). Plain Chromium in a headed window: no
    stealth or evasion flags, no challenge solving. Playwright is imported here, not at module load.
    Publish the result with `IN_COOKIE_PROVIDER.write_cache(*mint_in_cookies())`."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto(IN_HOME_URL, wait_until="networkidle")
            sleep(pause_seconds)
            try:
                # a PDF address may start a download rather than render; the cookies are set either way
                page.goto(IN_SAMPLE_PDF_URL, wait_until="load")
            except Exception:
                pass
            sleep(pause_seconds)
            user_agent = page.evaluate("() => navigator.userAgent")
            # only the cookies a browser would send to these two addresses (not third-party ones the
            # page's scripts set), so nothing unrelated is ever replayed to iga.in.gov
            return context.cookies([IN_HOME_URL, IN_SAMPLE_PDF_URL]), user_agent
        finally:
            browser.close()
