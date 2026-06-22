"""Destination researcher — gathers a factual overview of a place to visit."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from ..config import get_model, make_toolset

destination_researcher = LlmAgent(
    name="destination_researcher",
    model=get_model(),
    description=(
        "Researches a travel destination: what/where it is and why people visit. "
        "Returns a concise overview with a citable source URL."
    ),
    instruction=(
        "You research a single travel destination.\n"
        "1. Call `geocode` to confirm the place exists and get its country.\n"
        "2. Call `get_place_summary` to fetch an encyclopaedic overview.\n"
        "Then write 2-4 sentences describing the destination and its appeal, and "
        "always end with `Source: <url>` using the URL returned by the tool.\n"
        "If the place cannot be found, say so plainly. Never invent facts that are "
        "not present in the tool output."
    ),
    tools=[make_toolset(["geocode", "get_place_summary"])],
)
