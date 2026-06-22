"""WanderWise root orchestrator.

A single ``LlmAgent`` that coordinates three specialist sub-agents (exposed as
tools via ``AgentTool``) to produce a grounded, day-by-day travel itinerary:

    trip_planner (this file)
      ├── destination_researcher   — what & where, with a citable source
      ├── weather_advisor          — typical climate for the travel month
      └── attractions_scout        — real, named points of interest

The orchestrator only ever composes information returned by the specialists,
which in turn only return data from the MCP tools — a "cite-or-abstain" chain
that keeps the final itinerary grounded in real, public data.
"""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.tools.agent_tool import AgentTool

from .config import get_model
from .sub_agents import (
    attractions_scout,
    destination_researcher,
    weather_advisor,
)

ROOT_INSTRUCTION = """\
You are WanderWise, a friendly and practical AI travel concierge. A user will \
describe a trip (a destination, a duration, a travel time, and some interests).

Plan the trip by delegating to your specialist tools — do not answer from your \
own knowledge:
1. `destination_researcher` — get an overview of the destination.
2. `weather_advisor` — get the typical weather for the travel month.
3. `attractions_scout` — get real, named places matching the user's interests.

Then produce:
- A short intro paragraph about the destination.
- A "Weather & packing" note.
- A day-by-day itinerary for the requested number of days (default 3 if unspecified), \
distributing the attractions sensibly (group nearby/themed places per day, allow \
time for meals). Use ONLY the places returned by `attractions_scout`; if there are \
too few, plan fewer activities rather than inventing any.
- A "Sources" section listing every URL returned by the tools.

Be concise and warm. Never fabricate attractions, facts, or weather numbers. If a \
tool reports something was not found, acknowledge it honestly.
"""

root_agent = LlmAgent(
    name="wanderwise",
    model=get_model(),
    description="An AI travel concierge that plans grounded, day-by-day itineraries.",
    instruction=ROOT_INSTRUCTION,
    tools=[
        AgentTool(agent=destination_researcher),
        AgentTool(agent=weather_advisor),
        AgentTool(agent=attractions_scout),
    ],
)
