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

Cookie names (read from the real Mac mint of 2026-12-05, names and expiry only, by the prod agent;
Kansas sets five): `cf_clearance` (about 1 year) is Cloudflare's clearance cookie; `__cf_bm` (about 30
minutes) is its bot-management cookie, set alongside it. Both are listed as REQUIRED, so both are handed
to the client together. Neither has been shown necessary or sufficient (the route is unproven), and
requiring `__cf_bm` means the jar counts as stale after about 30 minutes; if a working route shows
`cf_clearance` alone is enough, drop `__cf_bm` here. The other three are site analytics
(`cf_zaraz_client`, `cfz_google-analytics_v4`, `cfzs_google-analytics_v4`), not required: CookieProvider
drops the whole jar when any required cookie has expired, and `cfzs_google-analytics_v4` lives about an
hour. The published file still carries every cookie the page set (the Fargate probe loads all unexpired
ones). Every Fargate probe with them loaded was still challenged (OPEN-1238, 2026-12-05).

STILL NOT KNOWN: whether a clearance cookie minted on one address is honoured from another. Cloudflare
normally ties `cf_clearance` to the address and browser (User-Agent) it was issued to; Michigan's
Barracuda cookies worked across addresses in testing, Cloudflare's did not in the Kansas probes. The
cache records the minting browser's User-Agent (`_meta.user_agent`) so a run can present the same one.
Nothing here tries to defeat the challenge: no solving, no stealth, no retry beyond CookieProvider's
single re-warm.
"""
import os

from openstates import settings
from .cookie_provider import CookieProvider

KS_COOKIE_PROVIDER = CookieProvider(
    name="ks",
    warm_up_url="https://www.kslegislature.gov",
    cookie_names=("cf_clearance", "__cf_bm"),
    cache_path=os.path.join(settings.CACHE_DIR, "ks_waf_cookies.json"),
)
