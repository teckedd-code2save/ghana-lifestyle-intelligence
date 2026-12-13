import base64
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response, HTMLResponse
from fastapi.staticfiles import StaticFiles

from lifestyle_intelligence.api import router
from lifestyle_intelligence.config import settings
from lifestyle_intelligence.db import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


LOGIN_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ghana Intelligence</title><style>body{font:18px/1.6 system-ui,sans-serif;background:#f4f8f5;color:#143e32;margin:0;min-height:100svh;display:grid;place-items:center}main{padding:2rem;max-width:32rem}h1{font-size:2.8rem;line-height:1.1;letter-spacing:-.04em}a{display:inline-block;padding:.8rem 1.3rem;background:#145342;color:white;text-decoration:none;border-radius:.6rem}small{display:block;margin-top:2rem;color:#536b60}</style><main><p>Ghana Intelligence</p><h1>Explore what we know.</h1><p>Research places, food and experiences. Follow sources, review evidence and discover the gaps.</p><a href="/workspace">Open workspace</a><small>Private workspace. Use your deployment login to continue.</small></main></html>"""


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
        if not valid and request.url.path == "/":
            return HTMLResponse(LOGIN_PAGE, headers={"Cache-Control":"private, no-store"})
        if not valid:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Ghana Intelligence", charset="UTF-8"'})
    return await call_next(request)

app.include_router(router)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.get("/workspace", include_in_schema=False)
@app.get("/", include_in_schema=False)
def researcher_workspace():
    return FileResponse(STATIC_DIR / "index.html")
