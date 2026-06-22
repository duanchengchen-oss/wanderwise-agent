"""Model selection and shared MCP wiring for the WanderWise agents.

The agents are model-agnostic. By default they use **Gemini** (the course's native
model, and what judges will run with a free AI Studio key). For regions where the
Gemini API is unavailable, set ``WANDERWISE_BACKEND=litellm`` to route every agent
through any OpenAI-compatible endpoint via LiteLLM — no code changes required.
"""

from __future__ import annotations

import os
import sys

from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

# Default Gemini model. Override with WANDERWISE_GEMINI_MODEL.
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def get_model():
    """Return the model object/string for every agent, per ``WANDERWISE_BACKEND``."""
    backend = os.getenv("WANDERWISE_BACKEND", "gemini").strip().lower()
    if backend in ("gemini", "google", ""):
        return os.getenv("WANDERWISE_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    if backend in ("litellm", "openai", "nvidia", "deepseek"):
        # Imported lazily so a Gemini-only install doesn't pay the LiteLLM cost.
        from google.adk.models.lite_llm import LiteLlm

        return LiteLlm(
            model=os.environ.get("LITELLM_MODEL", "openai/gpt-4o-mini"),
            api_base=os.environ.get("LITELLM_API_BASE"),
            api_key=os.environ.get("LITELLM_API_KEY"),
        )
    raise ValueError(f"unknown WANDERWISE_BACKEND={backend!r}")


def make_toolset(tool_filter: list[str]) -> McpToolset:
    """Connect to the local WanderWise MCP server over stdio, exposing a subset.

    Each specialist agent gets only the tools it needs (least privilege). The
    server is launched with the *current* interpreter so it shares this venv.
    """
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "wanderwise_tools.server"],
            ),
            timeout=30.0,
        ),
        tool_filter=tool_filter,
    )
