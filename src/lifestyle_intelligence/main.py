import base64
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from lifestyle_intelligence.api import router
from lifestyle_intelligence.config import settings
from lifestyle_intelligence.db import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

@app.middleware("http")
async def workspace_access(request: Request, call_next):
    password = os.getenv("WORKSPACE_PASSWORD")
    if password and request.url.path != "/health":
        value = request.headers.get("authorization", "")
        try:
            scheme, encoded = value.split(" ", 1)
            user, supplied = base64.b64decode(encoded, validate=True).decode().split(":", 1)
            valid = scheme.lower() == "basic" and secrets.compare_digest(user, "edward") and secrets.compare_digest(supplied.encode(), password.encode())
        except (ValueError, UnicodeError):
            valid = False
        if not valid:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Ghana Intelligence", charset="UTF-8"'})
    return await call_next(request)

app.include_router(router)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.get("/", include_in_schema=False)
def researcher_workspace():
    return FileResponse(STATIC_DIR / "index.html")
