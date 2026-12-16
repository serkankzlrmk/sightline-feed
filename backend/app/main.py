from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.source import source_status

settings = get_settings()

app = FastAPI(title="Sightline Feed API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    source = source_status(settings.source_db_path)
    return {"status": "ok" if source["ok"] else "degraded", "source": source}
