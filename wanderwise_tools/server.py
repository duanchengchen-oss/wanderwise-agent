"""WanderWise Tools — a custom MCP server (stdio).

This is the project's Model Context Protocol server. It exposes four travel
research tools backed entirely by free, key-less public APIs. The ADK agents in
``wanderwise/`` consume these tools over stdio via ``McpToolset`` — so the same
server can be reused by any MCP-capable client (Claude Desktop, the Gemini CLI,
Antigravity, etc.), not just our agents.

Run it directly for debugging:

    python -m wanderwise_tools.server      # speaks MCP over stdio

Every tool returns a plain JSON-serialisable dict and performs its own input
validation + SSRF-guarded HTTP (see ``wanderwise_tools.security`` / ``.apis``).
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from . import apis

mcp = FastMCP("wanderwise-tools")


@mcp.tool()
async def geocode(place: str) -> dict[str, Any]:
    """Resolve a place name to latitude/longitude and a canonical name.

    Args:
        place: A free-text place name, e.g. "Kyoto, Japan".

    Returns:
        A dict with ``found``, ``lat``, ``lon``, ``display_name`` and ``country``.
    """
    return await apis.geocode(place)


@mcp.tool()
async def get_weather(
    lat: float, lon: float, month: str | None = None
) -> dict[str, Any]:
    """Get the typical climate for a month at a location (climatology).

    Use this to advise travellers on what weather to expect. Based on real
    historical observations, not a forecast, so it works for trips months ahead.

    Args:
        lat: Latitude in decimal degrees.
        lon: Longitude in decimal degrees.
        month: Month name or number (e.g. "April" or 4). Defaults to current month.

    Returns:
        A dict with average highs/lows in Celsius, rainfall, and a text summary.
    """
    return await apis.get_weather(lat, lon, month=month)


@mcp.tool()
async def find_attractions(
    lat: float, lon: float, category: str = "sights", radius_m: int = 6000
) -> dict[str, Any]:
    """Find named points of interest near a coordinate.

    Args:
        lat: Latitude in decimal degrees.
        lon: Longitude in decimal degrees.
        category: One of "sights", "history", "nature", or "food".
        radius_m: Search radius in metres (200-20000).

    Returns:
        A dict with ``count`` and a list of ``attractions`` (name, kind, lat, lon).
    """
    return await apis.find_attractions(
        lat, lon, category=category, radius_m=radius_m
    )


@mcp.tool()
async def get_place_summary(place: str) -> dict[str, Any]:
    """Get a short encyclopaedic summary and canonical URL for a place.

    Args:
        place: A place name, e.g. "Kyoto".

    Returns:
        A dict with ``title``, ``extract`` (summary text) and a ``url`` to cite.
    """
    return await apis.get_place_summary(place)


def main() -> None:
    """Entry point: serve the tools over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
