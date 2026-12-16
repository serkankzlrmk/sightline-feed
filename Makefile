.PHONY: install dev-api dev-web test lint sync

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
