"""Structural tests for the multi-agent graph (no network / no model calls)."""

from google.adk.tools.mcp_tool import McpToolset


def test_root_agent_orchestrates_three_specialists():
    from wanderwise.agent import root_agent

    assert root_agent.name == "wanderwise"
    delegated = {getattr(t, "agent", None) and t.agent.name for t in root_agent.tools}
    assert delegated == {
        "destination_researcher",
        "weather_advisor",
        "attractions_scout",
    }


def test_each_specialist_owns_an_mcp_toolset():
    from wanderwise.sub_agents import (
        attractions_scout,
        destination_researcher,
        weather_advisor,
    )

    for agent in (destination_researcher, weather_advisor, attractions_scout):
        assert any(isinstance(t, McpToolset) for t in agent.tools), agent.name


def test_specialists_follow_least_privilege():
    """Each specialist is filtered to only the MCP tools it needs."""
    from wanderwise.sub_agents import (
        attractions_scout,
        destination_researcher,
        weather_advisor,
    )

    def filters(agent):
        return {
            tuple(t.tool_filter)
            for t in agent.tools
            if isinstance(t, McpToolset)
        }

    assert filters(destination_researcher) == {("geocode", "get_place_summary")}
    assert filters(weather_advisor) == {("geocode", "get_weather")}
    assert filters(attractions_scout) == {("geocode", "find_attractions")}
