"""Tests for the MCP server: tools are registered and delegate to the API layer."""

import pytest

from wanderwise_tools import server


async def test_all_four_tools_registered():
    tools = await server.mcp.list_tools()
    names = {t.name for t in tools}
    assert names == {"geocode", "get_weather", "find_attractions", "get_place_summary"}


async def test_tools_have_descriptions_and_schemas():
    # Good descriptions/schemas are what let an LLM call the tools correctly.
    tools = await server.mcp.list_tools()
    for t in tools:
        assert t.description and len(t.description) > 20
        assert t.inputSchema  # JSON schema generated from the type hints


async def test_geocode_tool_delegates(monkeypatch):
    async def fake_geocode(place):
        return {"found": True, "name": place, "lat": 1.0, "lon": 2.0}

    monkeypatch.setattr(server.apis, "geocode", fake_geocode)
    out = await server.geocode("Kyoto")
    assert out == {"found": True, "name": "Kyoto", "lat": 1.0, "lon": 2.0}


async def test_weather_tool_delegates(monkeypatch):
    async def fake_weather(lat, lon, *, month=None):
        return {"available": True, "month": month, "lat": lat}

    monkeypatch.setattr(server.apis, "get_weather", fake_weather)
    out = await server.get_weather(35.0, 135.0, month="April")
    assert out["available"] is True
    assert out["month"] == "April"
