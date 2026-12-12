"""Build a bounded retrieval index for hosts that cannot run gRPC or ONNX.

Only the published inventory enters this build. Never export a user's database.
"""

import json
import os
import re
import socket
from pathlib import Path
from tempfile import TemporaryDirectory

from milvus_lite.server import Server

# Add retrieval vocabulary independently of the test cases. No place IDs or rankings.
TOPICS = """
band bands concert performance music jazz dancing nightlife entertainment listen musicians
live music|live band|night out|date night|traditional food|local dishes|ghanaian food|
lunch dinner supper eat cuisine restaurant grill sushi japanese buffet seafood fish rice
fine dining|outdoor dining|family outing|budget meals|vegetarian|bar drinks cocktail
walk hiking trekking adventure nature outdoors wildlife birdwatching greenery rainforest
waterfalls swimming park trees trails mountains jungle birds canopy falls hike
history culture museums exhibitions art gallery heritage learning science royalty palace
castle forts monument coastal coast slavery colonial educational historic sculpture photography textiles
family activities|art and history|day trip|forest walk|guided tour|weekend getaway|historic sites
"""


def export(path, address):
    os.environ.update(
        DATABASE_URL="sqlite:///" + str(path / "seed.db"),
        MILVUS_URI="http://" + address,
        MILVUS_TOKEN="",
        MILVUS_COLLECTION="edge_export",
        SEMANTIC_MIN_COSINE="0.35",
    )
    from fastapi.testclient import TestClient

    from lifestyle_intelligence.db import SessionLocal
    from lifestyle_intelligence.ghana import load_inventory
    from lifestyle_intelligence.main import app
    from lifestyle_intelligence.researcher.worker import process_one_index_job
    from lifestyle_intelligence.semantic import build_semantic_service

    with TestClient(app) as client:
        with SessionLocal.begin() as db:
            load_inventory(db)
        service = build_semantic_service()
        while process_one_index_job(service):
            pass

        def get(endpoint):
            response = client.get("/api/" + endpoint)
            response.raise_for_status()
            return response.json()

        places = get("entities?limit=200")
        ids = {e["id"]: i for i, e in enumerate(places)}
        assert set(service.index.record_ids()) == {"entity:" + k for k in ids}
        menus = {k: data for k in ids if (data := get(f"entities/{k}/graph")["menus"])}
        words = set(re.findall(r"[a-z]{3,}", TOPICS.lower()))
        words.update(
            p
            for line in TOPICS.splitlines()
            if "|" in line
            for p in line.split("|")
            if p and len(p.split()) in (2, 3)
        )
        for e in places:
            words.update(re.findall(r"[a-z]{4,}", e["description"].lower()))
        terms = sorted(
            words - {"with", "from", "and", "that", "this", "for", "near", "through", "also", "the"}
        )
        postings = {}
        for term, vector in zip(terms, service.embeddings.embed(terms), strict=True):
            matches = service.index.search(vector, 5)
            if matches:
                postings[term] = [ids[k.removeprefix("entity:")] for k in matches]
        Path(__file__).with_name("inventory.json").write_text(
            json.dumps({"places": places, "menus": menus, "postings": postings}, ensure_ascii=False)
        )
        print(len(places), "places,", len(postings), "indexed terms")
        service.index.client.close()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            address = "127.0.0.1:" + str(sock.getsockname()[1])
        server = Server(str(Path(folder) / "index.db"), address)
        if not server.init() or not server.start():
            raise RuntimeError("Milvus Lite startup failed")
        try:
            export(Path(folder), address)
        finally:
            server.stop()
