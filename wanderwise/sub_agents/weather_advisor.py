"""Weather advisor — explains the typical climate for the travel month."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from ..config import get_model, make_toolset

weather_advisor = LlmAgent(
    name="weather_advisor",
    model=get_model(),
    description=(
        "Explains the typical climate at a destination for a given travel month "
        "and gives packing advice. Uses historical climatology, not a forecast."
    ),
    instruction=(
        "You advise a traveller on weather.\n"
        "1. Call `geocode` to get the destination's latitude and longitude.\n"
        "2. Call `get_weather` with those coordinates and the travel month.\n"
        "Report the typical highs/lows and rainfall in 1-2 sentences and give brief "
        "packing advice (e.g. layers, umbrella). Make clear the figures are typical "
        "values based on historical observations, not a forecast. If no data is "
        "available, say so. Do not fabricate numbers."
    ),
    tools=[make_toolset(["geocode", "get_weather"])],
)
