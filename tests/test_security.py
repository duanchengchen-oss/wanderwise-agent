"""Unit tests for the security boundary (validation + SSRF allowlist + redaction)."""

import pytest

from wanderwise_tools import security
from wanderwise_tools.security import SecurityError


@pytest.mark.parametrize(
    "url",
    [
        "https://nominatim.openstreetmap.org/search?q=kyoto",
        "https://api.open-meteo.com/v1/forecast",
        "https://archive-api.open-meteo.com/v1/archive",
        "https://overpass-api.de/api/interpreter",
        "https://en.wikipedia.org/api/rest_v1/page/summary/Kyoto",
    ],
)
def test_validate_url_allows_allowlisted_hosts(url):
    assert security.validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://en.wikipedia.org/x",  # not https
        "https://evil.example.com/x",  # off allowlist
        "https://nominatim.openstreetmap.org.evil.com/x",  # look-alike host
        "https://user:pass@en.wikipedia.org/x",  # embedded credentials
        "https://127.0.0.1/x",  # loopback literal
        "https://169.254.169.254/latest/meta-data",  # cloud metadata SSRF
        "https://10.0.0.5/x",  # private range
        "https://100.64.1.1/x",  # RFC 6598 carrier-grade NAT
    ],
)
def test_validate_url_rejects_bad_targets(url):
    with pytest.raises(SecurityError):
        security.validate_url(url)


def test_sanitize_text_strips_control_chars_and_clamps():
    assert security.sanitize_text("  Kyoto\x00\x07  ") == "Kyoto"
    long = "a" * 500
    assert len(security.sanitize_text(long)) <= security.MAX_TEXT_LEN


def test_sanitize_text_rejects_empty():
    with pytest.raises(SecurityError):
        security.sanitize_text("   \x00 ")


def test_validate_place_requires_letters():
    assert security.validate_place("São Paulo") == "São Paulo"
    with pytest.raises(SecurityError):
        security.validate_place("12345 !!!")


def test_validate_coord_range():
    assert security.validate_coord(35.0, 135.0) == (35.0, 135.0)
    with pytest.raises(SecurityError):
        security.validate_coord(120.0, 0.0)
    with pytest.raises(SecurityError):
        security.validate_coord(0.0, 200.0)


def test_redact_pii():
    out = security.redact_pii("mail me at a.b@example.com or call +1 415 555 1234")
    assert "[email]" in out
    assert "[phone]" in out
    assert "example.com" not in out
