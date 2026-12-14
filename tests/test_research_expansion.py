from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app
from lifestyle_intelligence.researcher import live_web as web


def test_protected_workspace_and_health(monkeypatch):
    monkeypatch.setenv("WORKSPACE_PASSWORD", "temporary-test-password")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert "Open workspace" in client.get("/").text
        assert client.get("/workspace").status_code == 401
        assert client.post("/api/goals", json={"title":"Test"}).status_code == 401
        assert client.get("/",auth=("edward","temporary-test-password")).status_code == 200
        assert client.get("/workspace",auth=("edward","wrong")).status_code == 401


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


def test_seed_pages_fan_out_even_when_discovery_is_down(monkeypatch):
    def read(url):
        if "duckduckgo" in url or "bing.com" in url:
            raise ValueError("Discovery unavailable")
        if url.endswith("/menu"):
            return "<main>Fufu GHS90</main>",url
        return '<title>A restaurant</title><a href="/menu">Our menu</a><a href="https://facebook.com/restaurant">Facebook</a>',url
    monkeypatch.setattr(web,"_read_url",read)
    monkeypatch.setattr(web,"_public_http_url",lambda u:True)
    findings=web.LiveWebResearchTool().research("Dining","",{"source_urls":["https://venue.example/"]})
    assert len(findings)==2
    assert not findings[0].attributes["booking_links"]
    assert any(f.attributes["listed_prices"] for f in findings)


def test_secondary_discovery_is_parsed(monkeypatch):
    def read(url):
        if "duckduckgo" in url:
            return "<html>No results</html>",url
        if "bing.com" in url:
            return "<rss><channel><item><title>Place</title><link>https://venue.example/</link><description>Ghana</description></item></channel></rss>",url
        return "<title>Place</title><main>Ghanaian dining in Accra</main>",url
    monkeypatch.setattr(web,"_read_url",read)
    monkeypatch.setattr(web,"_public_http_url",lambda u:True)
    findings=web.LiveWebResearchTool().research("Dining","",{})
    assert len(findings)==1
    assert findings[0].attributes["page_inspected"]


def test_generic_research_results_do_not_enter_lifestyle_inventory():
    scope={"area":"Accra","source_urls":["https://venue.example/"]}
    assert not web.relevant_source("Research - Wikipedia","Systematic investigation","https://en.wikipedia.org/wiki/Research","Research food and experiences",scope)
    assert not web.relevant_source("ResearchGate","Find and share research","https://researchgate.net/","Research food and experiences",scope)
    assert web.relevant_source("Our menu","Read the dishes","https://venue.example/menu","Research food and experiences",scope)
    assert web.relevant_source("Dining in Accra","Ghanaian dishes and seafood","https://example.org/accra","Research food and experiences",scope)


def test_menu_product_patterns_produce_named_price_candidates(monkeypatch):
    monkeypatch.setattr(web, "_public_http_url", lambda url: True)
    text = ("XPress Specials Gari Fotor with Egg, Fried Plantains, and Avocados ₵ 125.00 Add to cart "
            "XPress Specials Fried Rice with Chicken ₵ 125.00 Add to cart")
    attrs = web.LiveWebResearchTool._extract_attributes(text, [], "https://venue.example/menu")
    assert [(x["name"], x["price_minor"]) for x in attrs["menu_items"]] == [
        ("Gari Fotor with Egg, Fried Plantains, and Avocados", 12500),
        ("Fried Rice with Chicken", 12500),
    ]
    assert all(x["review"] == "needs_review" for x in attrs["menu_items"])


def test_targeted_source_uses_schema_and_skips_german_followups(monkeypatch):
    def read(url):
        assert "example.org" in url
        if url.endswith("/menu"):
            return '<html lang="de-DE"><main>Speisekarte</main></html>', url
        return """<title>Kitchen</title><main>Accra kitchen</main><a href="/menu">Menu</a>
        <script type="application/ld+json">{"@type":"Restaurant","name":"Kitchen",
        "address":{"addressLocality":"Accra"},"hasMenu":{"@type":"MenuItem","name":"Banku",
        "offers":{"priceCurrency":"GHS","price":"89.50"}}}</script>""", url
    monkeypatch.setattr(web, "_read_url", read)
    monkeypatch.setattr(web, "_public_http_url", lambda u: True)
    result = web.LiveWebResearchTool().research("Menu", "", {
        "source_urls":["https://example.org/"], "targeted":True})
    assert len(result) == 1
    assert result[0].attributes["city"] == "Accra"
    assert result[0].attributes["menu_items"][0]["price_minor"] == 8950
    assert not web.relevant_source("Accra restaurant","Willkommen auf der Seite für unsere Gäste",
                                   "https://example.org/", "restaurant", {"source_urls":["https://example.org/"]})


def test_language_policy_handles_untagged_french_english_and_dish_names():
    from lifestyle_intelligence.researcher.providers import language, accepted
    assert not accepted(language("Notre restaurant propose une sélection de plats pour toute la famille à Accra."))
    assert not accepted(language("Restaurante", "es"))
    assert accepted(language("Waakye, wele, shito GH₵120"))
    assert accepted(language("Visit our restaurant for dinner with friends and family in Accra."))
    assert accepted(language("Akwaaba","tw"))


def test_web_api_and_open_map_results_are_inspected(monkeypatch):
    from lifestyle_intelligence.researcher import providers
    calls = []
    def fetch(request):
        calls.append(request.full_url)
        if "tavily" in request.full_url:
            return {"results":[{"title":"Accra restaurant","url":"https://kitchen.example/",
                                "content":"Dining in Ghana"}]}
        return {"elements":[{"type":"node","id":123,"tags":{"name":"Kitchen","amenity":"restaurant",
                                   "website":"https://other.example/","addr:city":"Accra"}}]}
    def read(url):
        if "duckduckgo" in url or "bing.com" in url:
            raise ValueError("unavailable")
        return "<title>Kitchen</title><main>Visit our restaurant for dinner with friends in Accra</main>",url
    monkeypatch.setattr(providers,"fetch",fetch)
    monkeypatch.setattr(web,"_read_url",read)
    monkeypatch.setattr(web,"_public_http_url",lambda u:True)
    monkeypatch.setenv("TAVILY_API_KEY","fixture")
    results=web.LiveWebResearchTool().research("Restaurants","",{"area":"Accra","_multi_provider":True})
    assert len(calls)==2
    assert {r.attributes["provider"] for r in results}=={"Tavily","OpenStreetMap"}
    assert all(r.attributes["page_inspected"] for r in results)
    assert any(r.attributes.get("map_url")=="https://www.openstreetmap.org/node/123" for r in results)
