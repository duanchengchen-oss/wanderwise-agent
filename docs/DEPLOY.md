# Deploying WanderWise

WanderWise runs anywhere Python 3.10+ or Docker runs. Deployment is **optional**
for the capstone — the agent runs locally out of the box — but here are two
reproducible paths.

## 1. Docker (local or any VM)

```bash
cp .env.example .env          # then add your GOOGLE_API_KEY
docker compose up --build     # serves the ADK API on http://localhost:8000
```

The container runs `adk api_server`, which launches the custom MCP server as a
child process over stdio. Hardening applied in `docker-compose.yml`: non-root
user, read-only root filesystem, `no-new-privileges`, and a `tmpfs` for `/tmp`.

Smoke-test the running API:

```bash
curl -s http://localhost:8000/list-apps        # -> ["wanderwise"]
```

## 2. Google Cloud Run (managed, scale-to-zero)

```bash
# Build & push the image (replace PROJECT_ID / REGION).
gcloud builds submit --tag gcr.io/PROJECT_ID/wanderwise-agent

# Deploy. The API key is injected as an environment variable; for production,
# prefer Secret Manager (`--set-secrets GOOGLE_API_KEY=wanderwise-key:latest`).
gcloud run deploy wanderwise-agent \
  --image gcr.io/PROJECT_ID/wanderwise-agent \
  --region REGION \
  --port 8000 \
  --allow-unauthenticated \
  --set-env-vars GOOGLE_GENAI_USE_VERTEXAI=FALSE \
  --set-secrets GOOGLE_API_KEY=wanderwise-key:latest
```

Cloud Run gives a public HTTPS URL backed by the same image. Because the agent
is stateless and the MCP tools hit only public APIs, it scales to zero with no
extra infrastructure.

> 🔐 Never bake `GOOGLE_API_KEY` into the image or commit it. Use `--set-secrets`
> (Secret Manager) in production and `.env` (git-ignored) locally.

> ⚠️ The ADK API server ships **without authentication** — convenient for the
> demo, but anyone who can reach port 8000 can invoke the agent and consume your
> model quota. For any real public deployment, put it behind an authenticating
> reverse proxy (or Cloud Run with `--no-allow-unauthenticated` + IAM), or bind
> it to `127.0.0.1`.
