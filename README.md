# 🧭 WanderWise — an ADK multi-agent travel concierge

> Tell WanderWise where you want to go, when, and what you love — it returns a
> **grounded, day-by-day itinerary** with real attractions, real climate data,
> and cited sources. No hallucinated hotels, no made-up opening hours.

WanderWise is a capstone project for the **Kaggle × Google "5-Day AI Agents:
Intensive Vibe Coding"** course. It is built with the **Google Agent Development
Kit (ADK)** as a true multi-agent system, and every fact it uses comes through a
**custom Model Context Protocol (MCP) server** that talks only to free, key-less
public APIs.

**Track:** Concierge Agents.

---

## The problem

Trip planning is a research slog: you bounce between a dozen tabs to figure out
what's worth seeing, what the weather will be like, and how to fit it all into a
few days. General chatbots will happily *write* an itinerary — but they
confidently invent attractions, opening hours, and weather, because they're
working from memory, not data.

**WanderWise fixes the grounding problem.** A coordinating agent delegates to
specialists that can only answer using live tool results, and the final itinerary
is assembled *only* from those results — with a "Sources" section you can verify.

## Why agents?

Planning a trip is naturally **decomposable** and **tool-driven** — exactly what
an agentic system is good at:

- It needs **different kinds of lookups** (geocoding, climate, points of interest,
  encyclopaedic context) that map cleanly onto **specialist sub-agents**.
- Each step **feeds the next** (you must geocode before you can fetch weather or
  nearby attractions) — a planning/orchestration problem, not a single prompt.
- The answer must be **grounded in tools**, not model memory — so a tool-using
  agent architecture is the right shape, and an **MCP server** makes those tools
  reusable by any client.

## Architecture

![WanderWise architecture](docs/architecture.png)

A single **root orchestrator** (`trip_planner`) coordinates three specialist
sub-agents, each exposed to the orchestrator as an ADK `AgentTool`:

| Agent | Responsibility | MCP tools (least privilege) |
|-------|----------------|------------------------------|
| `trip_planner` (root) | Plans the trip, delegates, assembles the day-by-day itinerary | *(delegates only)* |
| `destination_researcher` | Factual overview of the destination + citable source | `geocode`, `get_place_summary` |
| `weather_advisor` | Typical climate for the travel month + packing advice | `geocode`, `get_weather` |
| `attractions_scout` | Real, notable, named points of interest by interest | `geocode`, `find_attractions` |

All tools are served by **`wanderwise-tools`**, a custom MCP server (stdio). The
agents consume it via ADK's `McpToolset`. Because it's a standard MCP server, the
exact same tools work in Claude Desktop, the Gemini CLI, or Antigravity — see
[`docs/mcp-client-config.json`](docs/mcp-client-config.json).

### How a request flows

1. You ask: *"Plan a 3-day trip to Kyoto in early April for food and historic temples."*
2. `trip_planner` calls `destination_researcher`, `weather_advisor`, and
   `attractions_scout` (each runs its own tool calls through the MCP server).
3. The MCP tools hit **OSM Nominatim** (geocode), **Open-Meteo archive**
   (climatology), **OSM Overpass** (attractions, ranked by notability), and the
   **Wikipedia REST API** (summary).
4. `trip_planner` assembles a day-by-day plan **only** from what the tools
   returned, and appends a **Sources** section.

## Course concepts demonstrated

The capstone asks for **at least 3** of the course's key concepts. WanderWise
demonstrates **five**:

| Concept | Where | How |
|---------|-------|-----|
| **Agent / multi-agent system (ADK)** | Code | `wanderwise/agent.py` + `wanderwise/sub_agents/` — 1 orchestrator + 3 specialists |
| **MCP server** | Code | `wanderwise_tools/server.py` — a hand-written stdio MCP server consumed via `McpToolset` |
| **Security features** | Code | `wanderwise_tools/security.py` — host allowlist (SSRF guard), input validation, redirect re-validation, PII redaction; `.env` never committed |
| **Deployability** | Docs/Code | `Dockerfile`, `docker-compose.yml` (hardened), and a Cloud Run recipe in [`docs/DEPLOY.md`](docs/DEPLOY.md) |
| **Agent skills / CLI** | Code | Runs via the ADK CLI (`adk web`, `adk run`) **and** a packaged `wanderwise` CLI |

## Quickstart

You need Python 3.10+ and a **free** Google AI Studio API key
(<https://aistudio.google.com/apikey>).

```bash
git clone https://github.com/duanchengchen-oss/wanderwise-agent
cd wanderwise-agent

# Configure your key
cp .env.example .env        # then edit .env and paste your GOOGLE_API_KEY

# Install (uv recommended; plain pip also works)
uv sync --extra dev         #  …or:  pip install -e ".[dev]"
```

### Run it

```bash
# One-shot from the command line:
uv run wanderwise "Plan a 3-day trip to Kyoto in early April for food and historic temples"

# …or the ADK web UI (chat with the agent, watch each tool call):
uv run adk web        # then open http://localhost:8000 and pick "wanderwise"

# …or the ADK terminal runner:
uv run adk run wanderwise
```

### Use the MCP server on its own

```bash
python -m wanderwise_tools.server   # speaks MCP over stdio
```

Register it with any MCP client using [`docs/mcp-client-config.json`](docs/mcp-client-config.json).

## Security

Security is built into the tool boundary, not bolted on (see
`wanderwise_tools/security.py`):

- **SSRF prevention** — every outbound request is checked against a strict **host
  allowlist**; private/loopback/link-local IPs and cloud-metadata addresses are
  refused. **Every redirect hop is re-validated**, so a 3xx can't bounce us
  off-allowlist.
- **Input validation** — free-text arguments are length-clamped and stripped of
  control characters; coordinates and categories are range/enum-checked.
- **No secrets in code** — only `.env.example` is committed; real keys live in a
  git-ignored `.env`. The MCP tools need **no API keys at all**.
- **Grounding guardrail** — agents are instructed to *cite or abstain*; the
  itinerary is assembled only from tool output, never invented.
- **PII minimisation** — a redactor masks emails/phone numbers before logging.

## Backends & regions

By default the agents use **Gemini** (`gemini-2.5-flash`). The Gemini API is
unavailable in a few regions; if that's you, set `WANDERWISE_BACKEND=litellm` to
route every agent through any OpenAI-compatible endpoint via LiteLLM — no code
changes (see `.env.example`).

## Testing

```bash
uv run pytest        # 34 tests: security/SSRF, API parsing (mocked), MCP wiring
```

HTTP is fully mocked, so the suite is fast, deterministic, and offline.

## Project structure

```
wanderwise/                 ADK agents
  agent.py                  root orchestrator (trip_planner)
  sub_agents/               destination_researcher, weather_advisor, attractions_scout
  config.py                 model selection (Gemini / LiteLLM) + MCP wiring
  cli.py                    `wanderwise "<query>"` entry point
wanderwise_tools/           the custom MCP server
  server.py                 FastMCP stdio server (4 tools)
  apis.py                   public-API clients (allowlist-guarded, retrying)
  security.py               allowlist / validation / redaction
tests/                      pytest suite (HTTP mocked)
docs/                       architecture diagram, DEPLOY.md, MCP client config
Dockerfile, docker-compose.yml
```

## Limitations & next steps

- Attraction ranking uses OSM tags (Wikidata/Wikipedia/`tourism=attraction`/
  heritage) as a notability proxy — good, but not a substitute for real
  popularity data.
- Climate figures are **typical** values from one recent reference year, not a
  forecast.
- Natural next steps: opening-hours/ticketing tools, multi-city routing, and a
  persistent user-preferences memory.

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgements

Built with [Google ADK](https://google.github.io/adk-docs/) and the
[Model Context Protocol](https://modelcontextprotocol.io). Data from
OpenStreetMap (Nominatim & Overpass), Open-Meteo, and Wikipedia — thank you to
those communities.
