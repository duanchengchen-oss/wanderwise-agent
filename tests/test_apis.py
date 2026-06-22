"""Unit tests for the public-API clients, with all HTTP mocked via respx."""

import httpx
import pytest
import respx

from wanderwise_tools import apis
from wanderwise_tools.security import SecurityError


@respx.mock
async def test_geocode_parses_nominatim():
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "name": "Kyoto",
                    "display_name": "Kyoto, Japan",
                    "lat": "35.0116",
                    "lon": "135.7681",
                    "address": {"country": "Japan", "country_code": "jp"},
                }
            ],
        )
    )
    out = await apis.geocode("Kyoto")
    assert out["found"] is True
    assert out["lat"] == pytest.approx(35.0116)
    assert out["country_code"] == "JP"


@respx.mock
async def test_geocode_not_found():
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=[])
    )
    out = await apis.geocode("Nowherecity")
    assert out["found"] is False


@respx.mock
async def test_get_weather_climatology_average():
    respx.get("https://archive-api.open-meteo.com/v1/archive").mock(
        return_value=httpx.Response(
            200,
            json={
                "daily": {
                    "temperature_2m_max": [18.0, 20.0, 22.0],
                    "temperature_2m_min": [8.0, 10.0, 12.0],
                    "precipitation_sum": [0.0, 2.0, 5.0],
                }
            },
        )
    )
    out = await apis.get_weather(35.0, 135.7, month="April")
    assert out["available"] is True
    assert out["avg_high_c"] == pytest.approx(20.0)
    assert out["avg_low_c"] == pytest.approx(10.0)
    assert out["rainy_days"] == 2  # two days >= 1.0 mm
    assert "°C" in out["summary"]


@respx.mock
async def test_find_attractions_dedupes_and_limits():
    respx.post("https://overpass-api.de/api/interpreter").mock(
        return_value=httpx.Response(
            200,
            json={
                "elements": [
                    {"tags": {"name": "Corner Cafe", "amenity": "cafe"}, "lat": 35.0, "lon": 135.7},
                    {"tags": {"name": "Kinkaku-ji", "tourism": "attraction", "wikidata": "Q1048590"}, "lat": 35.0, "lon": 135.7},
                    {"tags": {"name": "Kinkaku-ji", "tourism": "attraction"}, "lat": 35.0, "lon": 135.7},  # dup name
                    {"tags": {"name": "Museum", "tourism": "museum"}, "center": {"lat": 35.1, "lon": 135.8}},
                    {"tags": {"historic": "castle"}},  # unnamed -> skipped
                ]
            },
        )
    )
    out = await apis.find_attractions(35.0, 135.7, category="sights", limit=5)
    names = [a["name"] for a in out["attractions"]]
    assert "Kinkaku-ji" in names and "Museum" in names
    assert names[0] == "Kinkaku-ji"  # ranked first via wikidata notability
    assert names.count("Kinkaku-ji") == 1  # deduped
    assert "Corner Cafe" in names  # lower-ranked but still included
    assert out["count"] == 3


async def test_find_attractions_rejects_bad_category():
    with pytest.raises(SecurityError):
        await apis.find_attractions(35.0, 135.7, category="weapons")


@respx.mock
async def test_place_summary_parses_wikipedia():
    respx.get(
        "https://en.wikipedia.org/api/rest_v1/page/summary/Kyoto"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "type": "standard",
                "title": "Kyoto",
                "extract": "Kyoto is a city in Japan.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Kyoto"}},
            },
        )
    )
    out = await apis.get_place_summary("Kyoto")
    assert out["found"] is True
    assert out["url"].endswith("/wiki/Kyoto")


@respx.mock
async def test_place_summary_disambiguation_not_found():
    respx.get(
        "https://en.wikipedia.org/api/rest_v1/page/summary/Springfield"
    ).mock(return_value=httpx.Response(200, json={"type": "disambiguation"}))
    out = await apis.get_place_summary("Springfield")
    assert out["found"] is False


@respx.mock
async def test_place_summary_percent_encodes_title():
    # A crafted name must not inject path metacharacters into the Wikipedia path.
    route = respx.get(
        "https://en.wikipedia.org/api/rest_v1/page/summary/AC%2FDC"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"type": "standard", "title": "AC/DC", "extract": "band",
                  "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/AC/DC"}}},
        )
    )
    out = await apis.get_place_summary("AC/DC")
    assert out["found"] is True
    assert route.called  # matched the percent-encoded path, not a traversal


async def test_request_refuses_off_allowlist_url():
    with pytest.raises(SecurityError):
        await apis._request("GET", "https://evil.example.com/data")


@respx.mock
async def test_request_retries_then_succeeds(monkeypatch):
    # Avoid real sleeping during backoff.
    async def _no_sleep(_):
        return None

    monkeypatch.setattr(apis.asyncio, "sleep", _no_sleep)
    route = respx.get("https://en.wikipedia.org/api/rest_v1/page/summary/Kyoto")
    route.side_effect = [
        httpx.Response(503),  # transient -> retried
        httpx.Response(200, json={"type": "standard", "title": "Kyoto", "extract": "ok", "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Kyoto"}}}),
    ]
    out = await apis.get_place_summary("Kyoto")
    assert out["found"] is True
    assert route.call_count == 2


@respx.mock
async def test_request_revalidates_redirect_target(monkeypatch):
    async def _no_sleep(_):
        return None

    monkeypatch.setattr(apis.asyncio, "sleep", _no_sleep)
    # A redirect that tries to bounce us to a private metadata endpoint must fail.
    respx.get("https://en.wikipedia.org/api/rest_v1/page/summary/Evil").mock(
        return_value=httpx.Response(
            302, headers={"location": "https://169.254.169.254/latest/meta-data"}
        )
    )
    with pytest.raises((SecurityError, RuntimeError)):
        await apis.get_place_summary("Evil")
