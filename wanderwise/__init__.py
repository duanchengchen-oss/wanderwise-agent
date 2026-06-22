"""WanderWise — an ADK multi-agent travel concierge.

Exposing ``agent`` (and ``root_agent``) here lets the ADK CLI (`adk web`,
`adk run wanderwise`) auto-discover the app from the repository root.
"""

from . import agent
from .agent import root_agent

__all__ = ["agent", "root_agent"]
