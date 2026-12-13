"""Single-container query service for private CPU hosts with ephemeral storage.

On each boot load only the published Ghana seed. Do not accept curation on an
ephemeral volume. Run as a non-root user with one process per container.
"""

import os
import secrets
import socket
import subprocess
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse
from milvus_lite.server import Server


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def application():
    from lifestyle_intelligence.db import SessionLocal, init_db
    from lifestyle_intelligence.ghana import load_inventory
    from lifestyle_intelligence.main import STATIC_DIR, app
    from lifestyle_intelligence.reconcile import audit
    from lifestyle_intelligence.researcher.worker import process_one_index_job
    from lifestyle_intelligence.semantic import build_semantic_service

    init_db()
    with SessionLocal.begin() as session:
        load_inventory(session)
    service = build_semantic_service()
    while process_one_index_job(service):
        pass
    with SessionLocal() as session:
        report = audit(session, service.index)
        if report["missing"] or report["extra"] or not report["matched"]:
            raise RuntimeError(f"Incomplete index: {report}")
    print("Serving inventory", report, flush=True)
    shell = (STATIC_DIR / "index.html").read_text()
    start = shell.index('<a href="#research">')
    end = shell.index('<a href="#coverage">', start)
    shell = shell[:start] + '<small id="pending" hidden style="display:none"></small>' + shell[end:]
    shell = shell.replace(
        '<main class="wrap">',
        '<main class="wrap"><p class="note">Live Milvus search · Read-only Ghana inventory</p>',
    )

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        import re

        p = request.url.path
        if request.method == "GET":
            if p == "/":
                return HTMLResponse(shell)
            if p == "/static/workspace.js":
                from fastapi.responses import Response

                js = (STATIC_DIR / "workspace.js").read_text()
                js = js.replace('["research", "coverage", "review"]', '["coverage"]')
                return Response(js, media_type="text/javascript")
            if p in {
                "/health",
                "/static/workspace.css",
                "/api/entities",
                "/api/knowledge/coverage",
                "/api/knowledge/catalogue",
                "/api/knowledge/search",
            } or re.fullmatch(r"/api/entities/[0-9a-f-]{36}/(?:graph|evidence)", p):
                return await call_next(request)
        return JSONResponse({"detail": "Read-only search service"}, status_code=404)

    return app


def run():
    with TemporaryDirectory() as folder:
        pg = Path(folder) / "postgres"
        binaries = Path(find_spec("pgserver").origin).parent / "pginstall" / "bin"
        pg_port = port()
        password = secrets.token_hex(32)
        key = Path(folder) / "initpw"
        key.write_text(password)
        subprocess.run(
            [
                binaries / "initdb",
                "-D",
                pg,
                "--locale=C",
                "--encoding=UTF8",
                "--auth-local=trust",
                "--auth-host=scram-sha-256",
                "--username=search",
                f"--pwfile={key}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        key.unlink()
        ctl = [binaries / "pg_ctl", "-D", pg]
        subprocess.run(
            [*ctl, "-l", str(pg / "log"), "-o", f"-k '' -h 127.0.0.1 -p {pg_port}", "start"],
            check=True,
        )
        try:
            address = f"127.0.0.1:{port()}"
            server = Server(str(Path(folder) / "index.db"), address)
            if not server.init() or not server.start():
                raise RuntimeError("Milvus Lite failed to start")
            try:
                os.environ.update(
                    DATABASE_URL=f"postgresql+psycopg://search:{password}@127.0.0.1:{pg_port}/postgres",
                    MILVUS_URI=f"http://{address}",
                    MILVUS_TOKEN="",
                )
                uvicorn.run(
                    application(),
                    host="0.0.0.0",
                    port=int(os.environ.get("PORT", "7860")),
                    limit_concurrency=12,
                    access_log=False,
                )
            finally:
                server.stop()
        finally:
            subprocess.run([*ctl, "stop"], check=True)


if __name__ == "__main__":
    run()
