from pathlib import Path
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from lifestyle_intelligence.db import Base
from lifestyle_intelligence.ingest_media import ingest
from lifestyle_intelligence.models import KnowledgeIndexJob, ReviewStatus


@pytest.mark.parametrize("extension", ["png", "pdf", "jpg"])
def test_media_import_is_review_only_and_repeatable(tmp_path, extension):
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not font.exists() or not all(
        shutil.which(t) for t in ("tesseract", "pdftotext", "pdftoppm")
    ):
        pytest.skip("Install Tesseract, Poppler and DejaVu Sans for OCR validation")
    path = tmp_path / f"test.{extension}"
    image = Image.new("RGB", (960, 240), "white")
    ImageDraw.Draw(image).text(
        (40, 55), "JOLLOF RICE   GHS 75", font=ImageFont.truetype(str(font), 58), fill="black"
    )
    image.save(path)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    args = (path, "https://example.org/menu", "Lunch", tmp_path / "assets")
    with Session(engine) as session:
        record = ingest(session, *args)
        session.commit()
        assert "JOLLOF" in record.excerpt and "75" in record.excerpt
        assert record.claims[0].review_status == ReviewStatus.needs_review
        assert session.query(KnowledgeIndexJob).count() == 0
        assert (args[-1] / record.source_metadata["asset_key"]).read_bytes() == path.read_bytes()
        assert ingest(session, *args).id == record.id


def test_unknown_type_rejected(tmp_path):
    path = tmp_path / "wrong.png"
    path.write_bytes(b"not a png")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session, pytest.raises(ValueError, match="Expected"):
        ingest(session, path, "https://example.org/file", "Bad file", tmp_path)
