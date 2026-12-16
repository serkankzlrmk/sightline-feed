from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app import summaries
from app.api import router
from app.config import get_settings
from app.db import connect, migrate
from app.source import source_status

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Create or upgrade Feed's own database before serving requests.
    conn = connect(settings.db_path)
    try:
        migrate(conn)
        if settings.llm_provider != "fake":
            summaries.drop_fake(conn)  # dev-only summaries must never reach readers
    finally:
        conn.close()
    yield


app = FastAPI(title="Sightline Feed API", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_middleware(GZipMiddleware, minimum_size=1000)  # weak connections: compress JSON
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def feed_db_status() -> dict:
    try:
        conn = connect(settings.db_path)
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            cards = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        finally:
            conn.close()
    except Exception as exc:  # report, never crash the health check
        return {"ok": False, "error": type(exc).__name__}
    return {"ok": True, "schema_version": version, "cards": cards}


@app.get("/health")
def health() -> dict:
    source = source_status(settings.source_db_path)
    feed_db = feed_db_status()
    ok = source["ok"] and feed_db["ok"]
    return {"status": "ok" if ok else "degraded", "source": source, "feed_db": feed_db}
