"""Security helpers shared by the MCP tools.

WanderWise only ever talks to a small, fixed set of public, key-less APIs. We
treat every outbound request as untrusted and enforce three controls here:

1. A strict **host allowlist** (SSRF prevention). Even if a model or a crafted
   place name tried to coerce a request toward an internal address, the request
   is refused before any socket is opened.
2. **Input validation** at the tool boundary — reject empty / oversized / control
   character laden input rather than forwarding it to a downstream API.
3. **PII minimisation** — a redactor used for logs so we never persist emails or
   phone numbers that a user might type into a free-form query.

Keeping these in one tiny, well-tested module means the security story is easy to
audit and easy to demonstrate.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

# The complete set of hosts WanderWise is ever allowed to reach. Anything else is
# rejected. This is the core of the SSRF guard: the destination is pinned, not
# derived from user input.
ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "nominatim.openstreetmap.org",  # geocoding
        "api.open-meteo.com",  # weather forecast
        "archive-api.open-meteo.com",  # historical climate (climatology)
        "overpass-api.de",  # points of interest
        "en.wikipedia.org",  # destination summaries
    }
)

# Conservative caps so a single tool call can never balloon.
MAX_TEXT_LEN = 200
MAX_QUERY_LEN = 400

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)")


class SecurityError(ValueError):
    """Raised when input or a target URL fails a security check."""


def sanitize_text(value: str, *, max_len: int = MAX_TEXT_LEN) -> str:
    """Strip control characters and clamp length. Raises on empty input.

    Used at the tool boundary for every free-text argument (place names, etc.).
    """
    if not isinstance(value, str):
        raise SecurityError("expected a string value")
    cleaned = _CONTROL_CHARS.sub("", value).strip()
    if not cleaned:
        raise SecurityError("value must not be empty")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].strip()
    return cleaned


def validate_place(place: str) -> str:
    """Validate a place name argument and return its sanitised form."""
    cleaned = sanitize_text(place, max_len=MAX_TEXT_LEN)
    # A place name should contain at least one letter; reject pure punctuation.
    if not re.search(r"[^\W\d_]", cleaned, flags=re.UNICODE):
        raise SecurityError("place name must contain letters")
    return cleaned


def validate_coord(lat: float, lon: float) -> tuple[float, float]:
    """Validate a latitude/longitude pair."""
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError) as exc:
        raise SecurityError("coordinates must be numeric") from exc
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
        raise SecurityError("coordinates out of range")
    return lat_f, lon_f


def _is_private_host(host: str) -> bool:
    """True if the host is a literal private/loopback/link-local IP address."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # not an IP literal; allowlist check below governs it
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        return True
    # RFC 6598 carrier-grade NAT (100.64.0.0/10) is not flagged by is_private.
    if ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10"):
        return True
    return False


def validate_url(url: str) -> str:
    """Allow only https URLs whose host is on the allowlist.

    This is enforced for the initial request *and* re-checked for every redirect
    hop in :mod:`wanderwise_tools.apis`, so a 3xx cannot smuggle us off-allowlist.
    """
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise SecurityError(f"only https is permitted, got {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise SecurityError("credentials in URL are not permitted")
    host = (parsed.hostname or "").lower()
    if not host:
        raise SecurityError("URL has no host")
    if _is_private_host(host):
        raise SecurityError(f"refusing request to private address {host!r}")
    if host not in ALLOWED_HOSTS:
        raise SecurityError(f"host {host!r} is not on the allowlist")
    return url


def redact_pii(text: str) -> str:
    """Redact emails and phone numbers — used before logging user input."""
    text = _EMAIL.sub("[email]", text)
    text = _PHONE.sub("[phone]", text)
    return text
