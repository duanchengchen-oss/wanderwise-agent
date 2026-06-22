# WanderWise — container image.
# Runs the ADK API server, which itself launches the custom MCP server over
# stdio as a child process. A single image therefore contains the whole system.
FROM python:3.12-slim

# Keep Python lean and predictable in containers.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    GOOGLE_GENAI_USE_VERTEXAI=FALSE

WORKDIR /app

# Install dependencies first for better layer caching.
COPY pyproject.toml README.md ./
COPY wanderwise ./wanderwise
COPY wanderwise_tools ./wanderwise_tools
RUN pip install --no-cache-dir .

# Run as a non-root user (defence in depth).
RUN useradd --create-home --uid 10001 wander && chown -R wander:wander /app
USER wander

EXPOSE 8000

# Serve the agent as an HTTP API. The GOOGLE_API_KEY is supplied at runtime
# (e.g. `docker run -e GOOGLE_API_KEY=...` or via docker-compose env_file).
CMD ["adk", "api_server", "--host", "0.0.0.0", "--port", "8000"]
