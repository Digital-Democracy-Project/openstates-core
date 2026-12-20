"""
Per-jurisdiction WAF/cookie resilience profiles (OPEN-54).

Before this, Michigan was the only jurisdiction with any WAF/cookie resilience machinery, and
every piece of it was hand-wired specifically to MI: a rate limit
(`scrapers/mi/bills.py::MI_SCRAPELIB_RPM`), a `CookieProvider` instance (`mi_cookies.py`), a
circuit breaker (`scrapers/mi/_waf_circuit_breaker.py`), and retry-exclusion/UA-rotation-opt-out
flags baked into `MIResilientScraperMixin`. The archiver's `_fetch_bytes()`
(`openstates/cli/text_extract.py`) kept its own second, independent, incomplete copy of the same
idea (`if "legislature.mi.gov" in ...`), with no circuit breaker (OPEN-52) and no MI-specific
rate limit (OPEN-53).

This module is the single source of truth both the scraper base/mixin path and the archiver's
fetch path read from, so turning the same protections on for a newly-blocked jurisdiction is a
new entry in `RESILIENCE_PROFILES` below, not another two-repo hand-wiring pass.

Reproduces MI's current real settings exactly as its profile (not re-derived/re-tuned -- see
OPEN-21/22/23's own docstrings for how those specific values were arrived at) and adds FL's real
profile (OPEN-66's backfill investigation, 2026-08-15) as the second, validated case proving a
new jurisdiction is a config-only change.
"""
import os
import typing
from dataclasses import dataclass

from .cookie_provider import CookieProvider
from .ddp_manifest import manifest_value
from .mi_cookies import MI_COOKIE_PROVIDER
from .fl_cookies import FL_COOKIE_PROVIDER
from .in_cookies import IN_COOKIE_PROVIDER


@dataclass(frozen=True)
class WafResilienceProfile:
    """One jurisdiction's WAF/cookie resilience configuration.

    `netloc` is the hostname `_fetch_bytes()`/`request_resiliently` match a URL against to decide
    whether this profile applies -- a jurisdiction's scraper and its archiver fetches don't
    always target the exact same domain-of-record, so this is the netloc of the specific
    WAF-guarded site (e.g. flhouse.gov, not flsenate.gov), not the jurisdiction as a whole.
    """

    name: str
    netloc: str
    cookie_provider: CookieProvider
    requests_per_minute: int
    circuit_breaker_max_consecutive_blocks: int
    retry_excluded_exceptions: tuple
    user_agent_rotation_enabled: bool


def _mi_requests_per_minute() -> int:
    # OPEN-21: MI's rate limit has been env-configurable since it was first tuned -- preserved
    # here rather than hardcoding the default, so an operator overriding MI_SCRAPELIB_RPM today
    # doesn't lose that override under the generalized profile. OPEN-555: the env var still wins;
    # otherwise the manifest's waf.requests_per_minute, else 10 (the constant until step 4).
    return int(
        os.environ.get(
            "MI_SCRAPELIB_RPM", manifest_value("mi", "waf.requests_per_minute", 10)
        )
    )


# OPEN-555 (PLAN-state-specific-handling Phase 4): the numbers below are read from ddp-open-states'
# jurisdictions.yaml (waf.requests_per_minute, waf.max_consecutive_blocks); each literal is the
# fallback while a host or image still runs a manifest without the field, deleted only after both
# hosts and the image carry it.


RESILIENCE_PROFILES: typing.Dict[str, WafResilienceProfile] = {
    "mi": WafResilienceProfile(
        name="mi",
        netloc="legislature.mi.gov",
        cookie_provider=MI_COOKIE_PROVIDER,
        requests_per_minute=_mi_requests_per_minute(),
        circuit_breaker_max_consecutive_blocks=manifest_value(
            "mi", "waf.max_consecutive_blocks", 3
        ),
        retry_excluded_exceptions=(),  # set on the scraper via _resilience_retry_excluded_exceptions;
        # kept here at () rather than duplicating scrapelib.HTTPError/ConnectionError imports in
        # this module -- MIResilientScraperMixin still sets these directly (see its own docstring)
        # since they're a Scraper-only concept the archiver's function-based fetch has no
        # equivalent for.
        user_agent_rotation_enabled=False,
    ),
    "fl": WafResilienceProfile(
        name="fl",
        netloc="flhouse.gov",
        cookie_provider=FL_COOKIE_PROVIDER,
        # Not empirically tuned like MI's 10/min (OPEN-21) -- flhouse.gov showed no rate-limit-
        # shaped blocking in the OPEN-66 investigation, only the User-Agent bot-signature issue
        # fl_cookies.py's warm-up already fixes. Starts at the platform default's own conservative
        # sibling (MI's tuned value) as a precaution until real traffic says otherwise, not a
        # measured threshold.
        requests_per_minute=manifest_value("fl", "waf.requests_per_minute", 10),
        circuit_breaker_max_consecutive_blocks=manifest_value(
            "fl", "waf.max_consecutive_blocks", 3
        ),
        retry_excluded_exceptions=(),
        user_agent_rotation_enabled=False,
    ),
    # OPEN-1567 (HELD, nothing proven from a cloud host): Indiana's cookie hand-off. 4 a minute = the
    # 15-second pace the OPEN-1566 pilot proved from a Mac browser. The cookie provider is
    # published_only, and `_fetch_bytes` applies this profile to iga.in.gov ONLY when a published
    # cookie file exists; otherwise the BrowserClientProfile "in-iga" below keeps serving the archive.
    "in": WafResilienceProfile(
        name="in",
        netloc="iga.in.gov",
        cookie_provider=IN_COOKIE_PROVIDER,
        requests_per_minute=manifest_value("in", "waf.requests_per_minute", 4),
        circuit_breaker_max_consecutive_blocks=manifest_value(
            "in", "waf.max_consecutive_blocks", 3
        ),
        retry_excluded_exceptions=(),
        user_agent_rotation_enabled=False,
    ),
}


@dataclass(frozen=True)
class BrowserClientProfile:
    """OPEN-1487: one host the archive must ask politely, with a normal browser client name.

    Deliberately NOT a `WafResilienceProfile`: no cookie provider and no warm-up (no cookie is
    known to be needed), and not a key of `RESILIENCE_PROFILES`, which `check-jurisdiction-drift.py`
    compares with the manifest's `waf.profile` (California's is `none`, so adding a "ca" key there
    would be reported as drift). It reuses the same pieces `WafResilienceProfile` uses: the
    archive's per-profile rate limit and the consecutive-block circuit breaker (OPEN-52,
    `waf_circuit_breaker.py`). Here a "block" is an HTTP 403 from `netloc`.
    """

    name: str
    netloc: str
    # OPEN-1771: None = keep the archive's plain client name ("Mozilla") and the plain client's retries
    # and connect limit; the profile then only sets the pace (and the 403 count). A string = that browser
    # client name, and no retries (California, Indiana).
    user_agent: typing.Optional[str]
    requests_per_minute: int
    circuit_breaker_max_consecutive_blocks: int


# One Chrome client name for every browser-client host (OPEN-1524 moved it here from California's entry).
CHROME_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
)

# leginfo.legislature.ca.gov: the archive's first fetches (run ca-cc77976ed5db, 2026-12-10) were
# refused with HTTP 403 for about 80 minutes. The client name is the same Chrome string
# openstates-scrapers' scrapers/ca/events_web.py already sends to leginfo. 10/min and 3 blocks are
# MI's/FL's precaution, not measured for California; whether the client name is the cause is
# not proven (the cause could also be the request rate or the Fargate address range).
#
# iga.in.gov (OPEN-1524): the archive's plain client name is the single word "Mozilla", and
# iga.in.gov answers it with HTTP 200 and a small HTML shell instead of the PDF, so the first
# Indiana archive blocked all 1,774 bill-text documents. The full Chrome string on the same
# address returned the PDF (measured by hand, 4 requests; no 403/429). Pace 20/min: the 1,774
# documents then take about 89 minutes and fit the archive's 4 hour timeout with a wide margin
# (30/min would be about 59 minutes; California's 10/min would be about 3 hours). 20 rather than
# 30 because only 4 requests were ever measured against this host, so the slower pace is the
# careful one that still fits. The breaker count is for HTTP 403s, as for California; this host's
# failure shows as HTML with status 200, which the archive already counts as a blocked document.
#
# gc.nh.gov (OPEN-1771): New Hampshire answers the plain client name, and the archive's documents are
# stored in a burst at the start of each attempt (48 and 36 on 2026-12-20, about 24 requests a minute)
# until the host closes the connection and OPEN-323's guard stops the run at 5 in a row. So this entry
# sets a PACE ONLY: `user_agent=None` keeps the plain client name, since NH was never measured with the
# Chrome one. 10/min: 888 + 243 fetches then take about 113 minutes, inside the archive's 4 hour
# timeout; whether 10/min is slow enough is not yet measured (the pace is the knob).
BROWSER_CLIENT_PROFILES: typing.Dict[str, BrowserClientProfile] = {
    "ca-leginfo": BrowserClientProfile(
        name="ca-leginfo",
        netloc="leginfo.legislature.ca.gov",
        user_agent=CHROME_USER_AGENT,
        requests_per_minute=10,
        circuit_breaker_max_consecutive_blocks=3,
    ),
    "in-iga": BrowserClientProfile(
        name="in-iga",
        netloc="iga.in.gov",
        user_agent=CHROME_USER_AGENT,
        requests_per_minute=20,
        circuit_breaker_max_consecutive_blocks=3,
    ),
    "nh-gc": BrowserClientProfile(
        name="nh-gc",
        netloc="gc.nh.gov",
        user_agent=None,
        requests_per_minute=10,
        circuit_breaker_max_consecutive_blocks=3,
    ),
}


def browser_profile_for_netloc(netloc: str) -> typing.Optional[BrowserClientProfile]:
    """Return the browser-client profile whose `netloc` matches exactly, or None (every other
    host, which keeps the archive's plain client unchanged)."""
    for profile in BROWSER_CLIENT_PROFILES.values():
        if profile.netloc == netloc:
            return profile
    return None


def profile_for_netloc(netloc: str) -> typing.Optional[WafResilienceProfile]:
    """Return the resilience profile whose `netloc` matches, or None if this host has no
    profile -- the overwhelming majority of jurisdictions, by design (OPEN-54 explicitly scopes
    this to jurisdictions that have actually shown WAF-blocking symptoms, not preemptively)."""
    for profile in RESILIENCE_PROFILES.values():
        if profile.netloc == netloc:
            return profile
    return None
