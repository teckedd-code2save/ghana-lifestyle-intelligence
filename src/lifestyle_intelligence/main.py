from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from lifestyle_intelligence.api import router
from lifestyle_intelligence.config import settings
from lifestyle_intelligence.db import init_db

app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(router)
STATIC_DIR = Path(__file__).parent / "static"


@app.on_event("startup")
def startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.get("/", include_in_schema=False)
def researcher_workspace():
    return FileResponse(STATIC_DIR / "index.html")
