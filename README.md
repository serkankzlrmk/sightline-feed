# Sightline Feed

> Working name. The final name is still open.

A fast, login-free feed of humanitarian reports. Each report becomes one card:
date, topic, country, source organization, a short quote from the report, and an
optional AI summary. Every card links back to the official source.

Built for humanitarian staff who need to answer "what changed today in the
countries I follow?" in about 30 seconds, including on weak connections.

## Status

Early skeleton: a backend health check and a web page that shows it. The feed comes next.

## Local development

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22+.

```bash
make install
cp .env.example .env   # optional, defaults work locally
make sync              # copy source reports into Feed's DB as cards
make dev-api           # backend on http://localhost:8000
make dev-web           # web client on http://localhost:5173
make test
```

The backend reads source data read-only from a local SQLite file
(`data/sightline-slim.db` by default, set with `FEED_SOURCE_DB_PATH`). The `data/`
folder is gitignored. Without that file the app still runs and the health check
reports `degraded`.

## Layout

```
backend/   FastAPI app (feed API, share pages, sync job) + pytest
web/       SvelteKit client (web, PWA; store apps later via Capacitor)
deploy/    Docker Compose file and settings template for a server
```

## Running on a server

CI builds two ARM64 images from the `Dockerfile` (`--target api` and `--target web`)
and publishes them to GitHub Container Registry on every push to `main`.
`deploy/compose.yml` runs them as `feed-api` and `feed-web` behind an existing reverse
proxy: the API sits on a private network only the web server can reach, only the source
database file is mounted, read only, and logs are capped. Copy `deploy/env.example` to `.env`
next to the compose file and fill it in. The feed sync runs as
`docker exec feed-api python -m app.sync` (for example from cron).

## Principles

- **No login, no comments, no ads, no third-party tracking.**
- **Every claim links to its source.** AI summaries are clearly labeled.
- **Light by default.** Small first screen, works offline from cache.
- **Read-only consumer of Sightline data.** This project never writes to Sightline.

## License

[GNU AGPL v3](LICENSE).
