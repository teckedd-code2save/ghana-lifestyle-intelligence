from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app
from lifestyle_intelligence.researcher import live_web as web


def test_protected_workspace_and_health(monkeypatch):
    monkeypatch.setenv("WORKSPACE_PASSWORD", "temporary-test-password")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 401
        assert client.post("/api/goals", json={"title":"Test"}).status_code == 401
        assert client.get("/",auth=("edward","temporary-test-password")).status_code == 200
        assert client.get("/",auth=("edward","wrong")).status_code == 401


def test_research_fans_out_and_inspects_booking_and_menu(monkeypatch):
    queries = []
    def read(url):
        if "duckduckgo" in url:
            queries.append(url)
            return '<a class="result__a" href="https://venue.example/">Example restaurant</a>', url
        if url.endswith("/reserve"):
            return '<main>Reserve a table</main><input name="date" type="date" required>',url
        if url.endswith("/menu"):
            return '<main>Jollof rice GH₵120</main>',url
        return '<title>Example restaurant</title><main>Ghanaian cooking</main><nav><a href="/menu">Food menu</a><a href="/reserve">Book a table</a></nav>',url
    monkeypatch.setattr(web,"_read_url",read)
    monkeypatch.setattr(web,"_public_http_url",lambda u:True)
    tool=web.LiveWebResearchTool()
    findings=tool.research("Ghanaian dining","",{"area":"Accra"})
    assert len(queries)==4 and len(set(queries))==4
    assert len(findings)==3
    booking=next(x for x in findings if x.source_url.endswith("reserve"))
    assert booking.attributes["form_fields"][0]["required"]
    menu=next(x for x in findings if x.source_url.endswith("menu"))
    assert menu.attributes["listed_prices"][0]["listed_price_text"]=="GH₵120"
    assert not tool.errors
