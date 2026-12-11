from openstates.utils.resilience_profiles import (
    RESILIENCE_PROFILES,
    browser_profile_for_netloc,
    profile_for_netloc,
)


def test_mi_profile_reproduces_current_real_settings():
    """OPEN-54 AC: MI's current real resilience behavior must be reproduced exactly as its
    profile, not re-derived -- these values must match MI's original hardcoded constants
    (MAX_CONSECUTIVE_WAF_BLOCKS=3, MI_SCRAPELIB_RPM default 10, UA rotation disabled)."""
    mi = RESILIENCE_PROFILES["mi"]
    assert mi.netloc == "legislature.mi.gov"
    assert mi.circuit_breaker_max_consecutive_blocks == 3
    assert mi.requests_per_minute == 10
    assert mi.user_agent_rotation_enabled is False
    assert mi.cookie_provider.name == "mi"
    assert mi.cookie_provider.cookie_names == ("x-bni-fpc", "x-bni-rncf")


def test_fl_profile_is_a_real_second_jurisdiction_not_a_dummy():
    """OPEN-54 AC: a second jurisdiction's protections must be a config entry, not new code.
    FL is that real second profile (validated against the live WAF during the OPEN-66 backfill
    investigation, 2026-08-15), not a placeholder."""
    fl = RESILIENCE_PROFILES["fl"]
    assert fl.netloc == "flhouse.gov"
    assert fl.cookie_provider.name == "fl"
    assert fl.cookie_provider.cookie_names == ("session_cookie_mfhp",)


def test_profile_for_netloc_matches_known_host():
    assert profile_for_netloc("legislature.mi.gov").name == "mi"
    assert profile_for_netloc("flhouse.gov").name == "fl"


def test_profile_for_netloc_returns_none_for_unconfigured_host():
    # Explicitly out of scope per OPEN-54: no other jurisdiction gets a profile just because
    # this framework now exists -- only ones that have actually shown WAF-blocking symptoms.
    assert profile_for_netloc("flsenate.gov") is None
    assert profile_for_netloc("legislature.utah.gov") is None


def test_browser_profile_for_netloc_matches_only_leginfo_exactly():
    # OPEN-1487
    p = browser_profile_for_netloc("leginfo.legislature.ca.gov")
    assert p.name == "ca-leginfo"
    assert p.requests_per_minute == 10
    assert p.circuit_breaker_max_consecutive_blocks == 3
    assert "Chrome/" in p.user_agent
    assert browser_profile_for_netloc("legislature.ca.gov") is None
    assert browser_profile_for_netloc("flhouse.gov") is None


def test_leginfo_is_not_a_waf_cookie_profile_so_the_manifest_drift_check_is_unaffected():
    # OPEN-1487: RESILIENCE_PROFILES' keys are compared with the manifest's waf.profile.
    assert profile_for_netloc("leginfo.legislature.ca.gov") is None
    assert "ca" not in RESILIENCE_PROFILES


def test_iga_in_gov_browser_profile_matches_the_host_exactly_and_nothing_near_it():
    # OPEN-1524: same exact-match rule as California's profile
    p = browser_profile_for_netloc("iga.in.gov")
    assert p is not None and p.name == "in-iga"
    for near_miss in (
        "iga.in.gov.evil.example",
        "notiga.in.gov",
        "www.iga.in.gov",
        "in.gov",
        "evil-iga.in.gov",
        "",
    ):
        assert browser_profile_for_netloc(near_miss) is None, near_miss


def test_iga_in_gov_profile_sends_the_chrome_name_at_20_a_minute():
    # OPEN-1524: 1,774 documents must fit the archive's 4 hour timeout: at 20/min about 89 minutes
    p = browser_profile_for_netloc("iga.in.gov")
    assert p.requests_per_minute == 20
    assert 1774 / p.requests_per_minute < 4 * 60
    assert "Chrome/" in p.user_agent and p.user_agent != "Mozilla"
    assert p.circuit_breaker_max_consecutive_blocks == 3


def test_california_profile_is_unchanged_by_the_indiana_one():
    # OPEN-1524: both profiles share the one Chrome string; California keeps 10/min and its host
    ca = browser_profile_for_netloc("leginfo.legislature.ca.gov")
    assert ca.name == "ca-leginfo" and ca.requests_per_minute == 10
    assert ca.user_agent == browser_profile_for_netloc("iga.in.gov").user_agent
    # OPEN-1567: iga.in.gov now has a cookie profile too, but _fetch_bytes only uses it when a published file exists
    assert profile_for_netloc("iga.in.gov").name == "in"


def test_in_profile_is_published_only_replays_all_cookies_at_the_pilot_pace():
    """OPEN-1567: Indiana's cookie names are unknown, so every unexpired cookie is replayed."""
    p = RESILIENCE_PROFILES["in"]
    assert p.netloc == "iga.in.gov"
    assert p.cookie_provider.name == "in"
    assert p.cookie_provider.cache_path.endswith("in_waf_cookies.json")
    assert p.cookie_provider.cookie_names == ()
    assert p.cookie_provider.published_only is True
    assert p.requests_per_minute == 4  # one request every 15 seconds
    assert p.circuit_breaker_max_consecutive_blocks == 3
    assert p.user_agent_rotation_enabled is False
    assert profile_for_netloc("iga.in.gov").name == "in"
    assert profile_for_netloc("www.iga.in.gov") is None
    # the existing archive profile is untouched
    assert browser_profile_for_netloc("iga.in.gov").name == "in-iga"
    # no other provider changed its mode
    for key in ("mi", "fl", "ks"):
        if key in RESILIENCE_PROFILES:
            assert RESILIENCE_PROFILES[key].cookie_provider.published_only is False
            assert RESILIENCE_PROFILES[key].cookie_provider.cookie_names != ()
