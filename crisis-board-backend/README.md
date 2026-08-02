# Crisis Board — Backend

Real ingestion + AI analysis service for Crisis Board. This is not a mock —
every connector in `app/connectors/` hits a real, free, public data source:

| Source | What it feeds | Key required? |
|---|---|---|
| USGS Earthquake Feed | Earthquake Monitor, timeline | No |
| NOAA SWPC (planetary K-index) | Space Weather Watch | No |
| GDACS | Disaster/weather/conflict events on the timeline | No |
| ReliefWeb (UN OCHA) | Food Security, humanitarian events | No |
| BBC World / Al Jazeera RSS | General conflict/political events | No |
| open.er-api.com | Pakistan exchange rate | No |
| World Bank Indicators API | Pakistan inflation (CPI) | No |

AI analysis (categorization, severity, confidence, summarization, and the
"What May Happen Next" forecasts) runs on **your own Anthropic API key**.
If you also set an OpenAI and/or Google key, the orchestrator cross-checks
Claude's read against them and raises or lowers confidence based on
agreement — this is the "reduces hallucination" cross-check the product
brief calls for. Leave those two blank and it still runs fine on Claude alone.

**No AI keys at all?** The pipeline still fetches and stores real data, but
falls back to a low-confidence heuristic categorizer instead of pretending
to have run AI analysis — check `/api/health` to see which providers are
active.

## Local development

```bash
cp .env.example .env
# edit .env: at minimum set ANTHROPIC_API_KEY

docker compose up --build
```

The API comes up on `http://localhost:8000`. On boot it:
1. Creates tables (`Base.metadata.create_all`) if they don't exist yet.
2. Starts the APScheduler job (runs ingestion every `INGEST_INTERVAL_MINUTES`, default 5).
3. Kicks off one ingestion cycle immediately in the background so the dashboard isn't empty on first load.

Check it worked:
```bash
curl http://localhost:8000/api/health
curl -X POST http://localhost:8000/api/fetch-latest   # manual trigger, same as the frontend button
curl http://localhost:8000/api/indices
curl http://localhost:8000/api/events
```

## API surface

| Endpoint | Purpose |
|---|---|
| `GET /api/indices` | Latest value of all 15 indices |
| `GET /api/indices/{key}/history?hours=168` | Trend data for one index |
| `GET /api/events?category=&country=&limit=` | Crisis timeline |
| `GET /api/forecast/{topic}/{window}` | "What May Happen Next" — window is `short`/`medium`/`long` |
| `GET /api/pakistan/events` | Pakistan-filtered timeline |
| `GET /api/pakistan/economic` | Live FX + CPI readings |
| `POST /api/chat` | Grounded AI chat (answers only from current indices/events) |
| `POST /api/fetch-latest` | Manual ingestion trigger — wire this to the frontend button |

## Production deployment (no coding required beyond copy/paste)

**1. Database — Supabase**
- Create a project at supabase.com.
- Open the SQL editor, paste and run `schema.sql` from this repo.
- Copy the connection string from Settings → Database → Connection string (URI, "Session pooler" mode works well for this app).

**2. Backend — Railway or Render**
- Push this folder to a GitHub repo.
- Railway: New Project → Deploy from GitHub → select the repo. Add a Redis plugin (one click).
- Render: New → Web Service → point at the repo, runtime "Docker" (uses the included `Dockerfile`). Add a Render Redis instance.
- Set environment variables from `.env.example`:
  - `DATABASE_URL` → the Supabase connection string from step 1
  - `REDIS_URL` → provided automatically by Railway/Render's Redis add-on
  - `ANTHROPIC_API_KEY` → from console.anthropic.com
  - `OPENAI_API_KEY`, `GOOGLE_API_KEY` → optional, for the cross-check ensemble
  - `ALLOWED_ORIGINS` → your Netlify frontend URL
- Deploy. The scheduler starts automatically with the app — no separate cron service needed for the MVP. (For heavier load, move `run_ingestion_cycle` into a Railway/Render **Cron Job** hitting `POST /api/fetch-latest` instead of the in-process APScheduler, so ingestion survives web-worker restarts.)

**3. Frontend — Netlify**
- Point the dashboard's API base URL at your Railway/Render backend URL.
- Wire the "Fetch Latest Status" button to `POST /api/fetch-latest`.

**4. Verify**
- `GET /api/health` shows which AI providers are active.
- `GET /api/indices` should return 15 rows within a minute or two of first boot.
- Watch the Railway/Render logs for `Ingestion cycle complete: N new events` every 5 minutes.

## What's intentionally not included in this skeleton

- **Alembic migrations** — `schema.sql` + `create_all()` are enough to get running; add Alembic when the schema starts changing often in production.
- **JWT auth / role-based access** — `JWT_SECRET` is scaffolded in config but endpoints are open; add a real auth dependency before exposing this publicly.
- **n8n workflow export** — the scheduler here replaces n8n for the core ingestion loop; if you want visual workflow editing, point n8n's HTTP node at `POST /api/fetch-latest` on a 5-minute cron instead.
- **Mapbox/Leaflet tiles, alert delivery (email/webhook), audit logs** — the DB has an `alert_subscriptions` table ready, but the actual notification sender isn't wired up yet.
