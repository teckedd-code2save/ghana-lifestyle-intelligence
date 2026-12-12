"""Import a local source into the human review queue. No outbound fetch or auto-approval."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory

from pydantic import HttpUrl, TypeAdapter
from sqlalchemy import select, text

from lifestyle_intelligence.config import settings
from lifestyle_intelligence.db import SessionLocal, init_db
from lifestyle_intelligence.models import ExtractedClaim, SourceObservation

MAX_BYTES = 10 * 1024 * 1024


def extract(data):
    def run(*args):
        return subprocess.run(args, input=data, capture_output=True, timeout=30, check=True).stdout

    if data.startswith(b"%PDF-"):
        pages = (
            run("pdftotext", "-f", "1", "-l", "5", "-layout", "-", "-").decode("utf-8").split("\f")
        )
        if pages and not pages[-1].strip():
            pages.pop()
        with TemporaryDirectory() as temp:
            for n, page in enumerate(pages, 1):
                if not page.strip():
                    prefix = str(Path(temp) / "page")
                    run(
                        "pdftoppm",
                        "-f",
                        str(n),
                        "-l",
                        str(n),
                        "-singlefile",
                        "-scale-to",
                        "2000",
                        "-png",
                        "-",
                        prefix,
                    )
                    pages[n - 1] = subprocess.check_output(
                        ["tesseract", prefix + ".png", "stdout", "-l", "eng"], timeout=30
                    ).decode("utf-8")
        return "pdf", "\n".join(pages)
    if data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return "image", run("tesseract", "stdin", "stdout", "-l", "eng").decode("utf-8")
    raise ValueError("Expected PDF, PNG or JPEG")


def ingest(session, path, url, title, root):
    url = str(TypeAdapter(HttpUrl).validate_python(url))
    if not title.strip() or len(title) > 300:
        raise ValueError("Use a title of 1 to 300 characters")
    with path.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Maximum size is 10 MiB")
    digest = hashlib.sha256(data).hexdigest()
    sha = "sha256:" + digest
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": url + sha}
        )
    existing = session.scalar(
        select(SourceObservation).where(
            SourceObservation.content_hash == sha,
            SourceObservation.source_url == url,
            SourceObservation.source_type.in_(["image", "pdf"]),
        )
    )
    if existing and existing.source_metadata.get("collector") == "local_media":
        return existing
    kind, content = extract(data)
    content = content.replace("\x00", "").strip()
    if not content:
        raise ValueError("No readable text. Manual transcription required.")
    root.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=root, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, root / digest)
    observation = SourceObservation(
        source_url=url,
        title=title,
        source_type=kind,
        content_hash=sha,
        excerpt=content[:12000],
        source_metadata={
            "collector": "local_media",
            "asset_key": digest,
            "bytes": len(data),
            "text_truncated": len(content) > 12000,
            "page_limit": 5 if kind == "pdf" else 1,
        },
    )
    observation.claims.append(
        ExtractedClaim(
            subject=title, claim_type="media_transcript", value={"text": observation.excerpt}
        )
    )
    session.add(observation)
    session.flush()
    return observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--url", required=True)
    parser.add_argument("--title", required=True)
    args = parser.parse_args()
    init_db()
    with SessionLocal.begin() as session:
        observation = ingest(session, args.path, args.url, args.title, Path(settings.media_dir))
        result = {"observation_id": observation.id, "claims": [c.id for c in observation.claims]}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
