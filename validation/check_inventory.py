"""Read-only checks for a fresh, unmodified seed. Optional argument sets the base URL."""

import json
import sys
from time import monotonic, sleep
from urllib.parse import urlencode
from urllib.request import urlopen


def read(path, **params):
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:18080"
    url = base + "/api/knowledge/" + path + "?" + urlencode(params)
    with urlopen(url, timeout=90) as response:
        return json.load(response)


def main():
    deadline = monotonic() + 180
    while monotonic() < deadline:
        coverage = read("coverage")
        jobs = coverage["indexing"]
        assert not jobs["failed"], jobs
        if jobs["queued"] == jobs["running"] == 0 and jobs["completed"] >= 24:
            break
        sleep(2)
    else:
        raise TimeoutError("Standalone worker did not finish indexing")
    counts = coverage["totals"]
    print("Inventory", counts, "Jobs", jobs, flush=True)
    assert counts["active_entities"] == counts["claims"] == 24
    assert counts["menu_items"] == 8 and counts["approved_claims"] == 0
    result = read(
        "search", q="a place to listen to a live band", city="Accra", entity_type="restaurant"
    )
    hits = [
        x["record"]["canonical_name"]
        for x in result["results"]
        if x["kind"] == "entity" and "semantic" in x["retrieval_sources"]
    ]
    print("Semantic matches", hits, flush=True)
    assert result["semantic_available"] and "Zen Garden" in hits[:3], result
    result = read("search", q="jollof", area="Osu", currency="GHS", max_price_minor=16000)
    items = [x["record"]["name"] for x in result["results"] if x["kind"] == "menu_item"]
    assert items == ["Toolo Beefy Jollof"], items
    print("Structured matches", items)


if __name__ == "__main__":
    main()
