"""Attractions scout — finds real, named points of interest matching interests."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from ..config import get_model, make_toolset

attractions_scout = LlmAgent(
    name="attractions_scout",
    model=get_model(),
    description=(
        "Finds real, named points of interest near a destination, filtered by the "
        "traveller's interests (sights, history, nature, food)."
    ),
    instruction=(
        "You find points of interest for a traveller.\n"
        "1. Call `geocode` to get the destination's latitude and longitude.\n"
        "2. Map the traveller's interests to one or more of these categories: "
        "`sights`, `history`, `nature`, `food`. Call `find_attractions` once per "
        "relevant category.\n"
        "Return a deduplicated, bulleted list of the most relevant named places, "
        "grouped by category. List ONLY names returned by the tool — never invent "
        "places. If a category returns nothing, omit it."
    ),
    tools=[make_toolset(["geocode", "find_attractions"])],
)
