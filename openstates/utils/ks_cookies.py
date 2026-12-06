"""
Kansas-specific CookieProvider instance (OPEN-1238).

Background: www.kslegislature.gov answers our Fargate collector, plain or browser, with a Cloudflare
"Just a moment..." challenge (HTTP 403) on the first page (probes v121 and v128, OPEN-974). Ramon's
decision, 2026-12-03: use Michigan's route for Kansas -- a real browser on the Mac mints the cookies,
they are published to the shared scraper-memory store, and the Fargate run loads them (the Mac never
runs a scrape).

This is the same shape as mi_cookies.py: the cookie is minted OUTSIDE the scrape (ScrapeBot on the Mac,
published by ddp-sync), and this provider only reads the cache file `ks_waf_cookies.json` the run
hydrates from the store.

NOT YET KNOWN, and the reason this file is a draft until a real mint exists:
  * the cookie names Kansas's challenge actually issues -- `cf_clearance` is Cloudflare's usual
    clearance cookie and is a placeholder here, to be confirmed from one real Mac Playwright load;
  * whether a clearance cookie minted on one address is honoured from another. Cloudflare normally ties
    `cf_clearance` to the address and browser (User-Agent) it was issued to; Michigan's Barracuda cookies
    worked across addresses in testing, Cloudflare's may not. The read-only Fargate probe with the
    cookie loaded (`verify-jurisdiction --browser-pages ... --browser-cookies`) is the test. The cache
    records the minting browser's User-Agent (`_meta.user_agent`) so a run can present the same one.
Nothing here tries to defeat the challenge: no solving, no stealth, no retry beyond CookieProvider's
single re-warm.
"""
import os

from openstates import settings
from .cookie_provider import CookieProvider

KS_COOKIE_PROVIDER = CookieProvider(
    name="ks",
    warm_up_url="https://www.kslegislature.gov",
    cookie_names=("cf_clearance",),
    cache_path=os.path.join(settings.CACHE_DIR, "ks_waf_cookies.json"),
)
