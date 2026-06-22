"""A thin command-line entry point for WanderWise.

Lets you run the full multi-agent pipeline without the web UI:

    wanderwise "Plan 3 days in Kyoto in early April for food and temples"

This complements the ADK CLI (`adk run wanderwise`, `adk web`); both drive the
same ``root_agent``.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from dotenv import load_dotenv

DEFAULT_QUERY = (
    "Plan a 3-day trip to Kyoto, Japan in early April for someone who loves "
    "food and historic temples."
)


async def run_query(query: str) -> str:
    """Run the orchestrator end-to-end and return the final itinerary text."""
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    from .agent import root_agent

    runner = InMemoryRunner(agent=root_agent, app_name="wanderwise")
    session = await runner.session_service.create_session(
        app_name="wanderwise", user_id="cli"
    )
    message = types.Content(role="user", parts=[types.Part(text=query)])
    final_text: list[str] = []
    async for event in runner.run_async(
        user_id="cli", session_id=session.id, new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    final_text.append(part.text)
    return "".join(final_text).strip()


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="WanderWise — an AI travel concierge."
    )
    parser.add_argument(
        "query",
        nargs="*",
        help="Your trip request (quote it). Falls back to a sample query.",
    )
    args = parser.parse_args()
    query = " ".join(args.query).strip() or DEFAULT_QUERY
    print(f"\n🧭  WanderWise is planning:\n    {query}\n", file=sys.stderr)
    print(asyncio.run(run_query(query)))


if __name__ == "__main__":
    main()
