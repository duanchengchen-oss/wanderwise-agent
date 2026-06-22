"""Async clients for the free, key-less public APIs WanderWise relies on.

Every outbound call goes through :func:`_request`, which:

* validates the target against the host allowlist (``security.validate_url``);
* re-validates every redirect hop (a 3xx cannot move us off-allowlist);
* retries transient failures (429 / 5xx / network) with exponential backoff;
* sends a descriptive ``User-Agent`` (required by the OSM Nominatim policy).

No API keys are involved anywhere in this module — that is deliberate, so the
project is reproducible by anyone and there is nothing secret to leak.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Any
from urllib.parse import quote

import httpx

from .security import (
    SecurityError,
    validate_coord,
    validate_place,
    validate_url,
)

USER_AGENT = "WanderWise/0.1 (Kaggle AI Agents capstone; +https://github.com/duanchengchen-oss/wanderwise-agent)"
DEFAULT_TIMEOUT = 20.0
MAX_RETRIES = 3
MAX_REDIRECTS = 3

# ---- API endpoints (all on allowlisted hosts) -----------------------------
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OVERPASS = "https://overpass-api.de/api/interpreter"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"


async def _request(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
) -> httpx.Response:
    """Perform a guarded HTTP request with allowlist enforcement + backoff."""
    validate_url(url)  # initial target must be on the allowlist
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    last_exc: Exception | None = None
    # follow_redirects is False so we can re-validate each Location ourselves.
    # trust_env is False so a stray *_PROXY env var cannot silently reroute these
    # allowlisted requests through an untrusted proxy.
    async with httpx.AsyncClient(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=False,
        headers=headers,
        trust_env=False,
    ) as client:
        for attempt in range(MAX_RETRIES):
            try:
                current = url
                for _hop in range(MAX_REDIRECTS + 1):
                    resp = await client.request(
                        method, current, params=params, data=data
                    )
                    if resp.is_redirect:
                        location = resp.headers.get("location", "")
                        if not location:
                            raise SecurityError("redirect without a Location header")
                        # Resolve relative redirects against the current URL, then
                        # re-validate the absolute target before following it.
                        nxt = str(httpx.URL(current).join(location))
                        validate_url(nxt)  # SSRF guard on the redirect target
                        current, params, data = nxt, None, None
                        continue
                    if resp.status_code == 429 or resp.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            "transient", request=resp.request, response=resp
                        )
                    resp.raise_for_status()
                    return resp
                raise SecurityError("too many redirects")
            except (httpx.HTTPStatusError, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(0.5 * (2**attempt))
    raise RuntimeError(f"request to {url} failed after retries: {last_exc}")


# ---------------------------------------------------------------------------
# Geocoding (OSM Nominatim)
# ---------------------------------------------------------------------------
async def geocode(place: str) -> dict[str, Any]:
    """Resolve a place name to coordinates and a canonical display name."""
    place = validate_place(place)
    resp = await _request(
        "GET",
        NOMINATIM,
        params={"q": place, "format": "jsonv2", "limit": 1, "addressdetails": 1},
    )
    results = resp.json()
    if not results:
        return {"found": False, "query": place}
    top = results[0]
    addr = top.get("address", {})
    return {
        "found": True,
        "query": place,
        "name": top.get("name") or top.get("display_name", "").split(",")[0],
        "display_name": top.get("display_name"),
        "lat": float(top["lat"]),
        "lon": float(top["lon"]),
        "country": addr.get("country"),
        "country_code": (addr.get("country_code") or "").upper(),
    }


# ---------------------------------------------------------------------------
# Weather / climatology (Open-Meteo)
# ---------------------------------------------------------------------------
def _month_to_number(month: str | int) -> int:
    if isinstance(month, int):
        if 1 <= month <= 12:
            return month
        raise SecurityError("month out of range")
    names = [
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
    ]
    key = str(month).strip().lower()[:3]
    for i, n in enumerate(names, start=1):
        if n.startswith(key):
            return i
    raise SecurityError(f"unrecognised month {month!r}")


async def get_weather(
    lat: float,
    lon: float,
    *,
    month: str | int | None = None,
    reference_year: int | None = None,
) -> dict[str, Any]:
    """Return typical climate for a month at a location (climatology).

    We deliberately use the historical archive averaged over a representative
    year rather than a short-range forecast, because trips are usually planned
    weeks or months out ("early April"). The result is grounded in real
    observations, not invented by the model.
    """
    lat, lon = validate_coord(lat, lon)
    m = _month_to_number(month) if month is not None else _dt.date.today().month
    # Use a recent complete year as the climatological reference.
    year = reference_year or (_dt.date.today().year - 1)
    start = _dt.date(year, m, 1)
    end_month = m % 12 + 1
    end_year = year + (1 if end_month == 1 else 0)
    end = _dt.date(end_year, end_month, 1) - _dt.timedelta(days=1)
    resp = await _request(
        "GET",
        OPEN_METEO_ARCHIVE,
        params={
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": "auto",
        },
    )
    daily = resp.json().get("daily", {})
    tmax = [t for t in daily.get("temperature_2m_max", []) if t is not None]
    tmin = [t for t in daily.get("temperature_2m_min", []) if t is not None]
    precip = [p for p in daily.get("precipitation_sum", []) if p is not None]
    if not tmax or not tmin:
        return {"available": False, "month": m, "reference_year": year}
    avg_high = round(sum(tmax) / len(tmax), 1)
    avg_low = round(sum(tmin) / len(tmin), 1)
    total_precip = round(sum(precip), 1)
    rainy_days = sum(1 for p in precip if p >= 1.0)
    return {
        "available": True,
        "month": m,
        "reference_year": year,
        "avg_high_c": avg_high,
        "avg_low_c": avg_low,
        "total_precip_mm": total_precip,
        "rainy_days": rainy_days,
        "summary": (
            f"Typical highs around {avg_high}°C and lows around {avg_low}°C, "
            f"with about {rainy_days} rainy days and {total_precip} mm total rainfall "
            f"(based on {year} observations)."
        ),
    }


# ---------------------------------------------------------------------------
# Points of interest (OSM Overpass)
# ---------------------------------------------------------------------------
# Each category maps to one or more OSM tag filters. We deliberately include
# notable places of worship (temples/shrines/churches that carry a wikidata id)
# under "history" and "sights" so iconic landmarks surface, not just markers.
_CATEGORY_FILTERS: dict[str, list[str]] = {
    "sights": [
        '["tourism"~"attraction|museum|gallery|viewpoint"]',
        '["historic"~"monument|memorial|castle|ruins|archaeological_site"]',
        '["amenity"="place_of_worship"]["wikidata"]',
    ],
    "history": [
        '["historic"]',
        '["amenity"="place_of_worship"]["wikidata"]',
        '["tourism"="museum"]',
    ],
    "nature": [
        '["leisure"~"park|garden|nature_reserve"]',
        '["tourism"="viewpoint"]',
    ],
    "food": [
        '["amenity"~"restaurant|cafe"]',
    ],
}


def _notability(tags: dict[str, Any]) -> int:
    """Rank POIs so well-known landmarks beat unnamed markers / generic shops.

    OSM does not expose popularity, but the presence of a Wikidata/Wikipedia link
    or a ``tourism=attraction`` tag is a strong, freely-available proxy for "a
    place travellers actually visit".
    """
    score = 0
    if tags.get("tourism") == "attraction":
        score += 4  # explicitly flagged as a visitor attraction
    if tags.get("wikidata"):
        score += 3
    if tags.get("wikipedia"):
        score += 2
    if tags.get("heritage") or tags.get("heritage:operator"):
        score += 2  # listed/UNESCO heritage sites
    if tags.get("name:en"):
        score += 1
    return score


async def find_attractions(
    lat: float,
    lon: float,
    *,
    category: str = "sights",
    radius_m: int = 6000,
    limit: int = 12,
) -> dict[str, Any]:
    """Find notable, named points of interest near a coordinate via Overpass.

    Candidates are over-fetched then ranked by :func:`_notability` so the most
    recognisable places are returned first.
    """
    lat, lon = validate_coord(lat, lon)
    category = category.strip().lower()
    if category not in _CATEGORY_FILTERS:
        raise SecurityError(
            f"unknown category {category!r}; choose from {sorted(_CATEGORY_FILTERS)}"
        )
    radius_m = max(200, min(int(radius_m), 20000))
    limit = max(1, min(int(limit), 30))
    # Give EACH selector its own `out` budget. Otherwise a very broad selector
    # (e.g. historic=*) floods the response and starves more valuable selectors
    # (e.g. tourism=attraction) before we ever get to rank them.
    per = min(220, max(120, limit * 15))
    statements = "".join(
        f"(node{f}(around:{radius_m},{lat},{lon});"
        f"way{f}(around:{radius_m},{lat},{lon}););out center {per};"
        for f in _CATEGORY_FILTERS[category]
    )
    query = f"[out:json][timeout:25];{statements}"
    resp = await _request("POST", OVERPASS, data={"data": query})
    elements = resp.json().get("elements", [])
    seen: set[str] = set()
    candidates: list[tuple[int, dict[str, Any]]] = []
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name:en") or tags.get("name")
        if name:
            name = name.split(";")[0].strip()  # OSM multi-value names
        if not name or name in seen:
            continue
        seen.add(name)
        center = el.get("center", {})
        candidates.append(
            (
                _notability(tags),
                {
                    "name": name,
                    "kind": (
                        tags.get("tourism")
                        or tags.get("historic")
                        or tags.get("leisure")
                        or tags.get("amenity")
                    ),
                    "lat": el.get("lat") or center.get("lat"),
                    "lon": el.get("lon") or center.get("lon"),
                },
            )
        )
    # Highest notability first; stable on name for deterministic output.
    candidates.sort(key=lambda sc: (-sc[0], sc[1]["name"]))
    pois = [poi for _score, poi in candidates[:limit]]
    return {"category": category, "count": len(pois), "attractions": pois}


# ---------------------------------------------------------------------------
# Destination summary (Wikipedia REST)
# ---------------------------------------------------------------------------
async def get_place_summary(place: str) -> dict[str, Any]:
    """Return a short encyclopaedic summary + canonical URL for a place."""
    place = validate_place(place)
    # Percent-encode the title so it stays a single path segment — a crafted
    # name cannot inject "/", "?", "#" or "../" into the Wikipedia REST path.
    title = quote(place.replace(" ", "_"), safe="")
    resp = await _request("GET", WIKI_SUMMARY + title)
    data = resp.json()
    if data.get("type") == "disambiguation" or "extract" not in data:
        return {"found": False, "query": place}
    return {
        "found": True,
        "title": data.get("title"),
        "extract": data.get("extract"),
        "url": data.get("content_urls", {}).get("desktop", {}).get("page"),
    }
