.PHONY: install dev-api dev-web test lint sync serve

install:
	cd backend && uv sync
	cd web && npm install

dev-api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-web:
	cd web && npm run dev

test:
	cd backend && uv run pytest -q
	cd web && npm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd web && npm run check && npm run lint

sync:
	cd backend && uv run python -m app.sync

# Production build served from this machine, for testing on a phone.
# The API stays on loopback; only the web server is reachable (port 4173).
# ORIGIN is the address the phone uses, e.g. this Mac's Tailscale IP.
ORIGIN ?= http://localhost:4173
serve:
	cd web && npm run build
	(cd backend && exec uv run uvicorn app.main:app --host 127.0.0.1 --port 8000) & API=$$!; \
	trap 'kill $$API' EXIT INT TERM; \
	cd web && FEED_API_URL=http://127.0.0.1:8000 PORT=4173 ORIGIN=$(ORIGIN) node build
