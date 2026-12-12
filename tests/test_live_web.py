from lifestyle_intelligence.researcher.live_web import (
    _SearchParser,
    _TextParser,
    _public_http_url,
)


def test_search_parser_extracts_result_links():
    parser = _SearchParser()
    parser.feed(
        '<a class="result__a" href="https://example.org/place">Example Place</a>'
        '<div class="result__snippet">Restaurant details</div>'
    )
    assert parser.results[0]["url"] == "https://example.org/place"
    assert parser.results[0]["title"] == "Example Place"


def test_page_parser_ignores_script_and_navigation_text():
    parser = _TextParser()
    parser.feed(
        "<html><head><title>Venue Menu</title></head>"
        "<body><nav>Navigation</nav><main>Jollof rice GH₵80</main>"
        "<script>not evidence</script></body></html>"
    )
    assert parser.title.strip() == "Venue Menu"
    assert "Jollof rice GH₵80" in " ".join(parser.parts)
    assert "not evidence" not in " ".join(parser.parts)
    assert "Navigation" not in " ".join(parser.parts)


def test_private_network_urls_are_rejected():
    assert _public_http_url("http://127.0.0.1/admin") is False
    assert _public_http_url("http://localhost/") is False

def test_extracts_candidate_menu_price_contact_and_booking_signals():
    from lifestyle_intelligence.researcher.live_web import LiveWebResearchTool

    attributes = LiveWebResearchTool._extract_attributes(
        "Our menu has jollof rice GH₵ 85. Call +233 24 123 4567 or email "
        "hello@example.org for reservations and WhatsApp enquiries.",
        [],
        "https://example.org/menu",
    )
    assert attributes["menu_page_candidate"] is True
    assert attributes["listed_prices"][0]["listed_price_text"] == "GH₵ 85"
    assert attributes["phones"] == ["+233 24 123 4567"]
    assert attributes["emails"] == ["hello@example.org"]
    assert "phone" in attributes["booking_channels_mentioned"]
    assert "whatsapp" in attributes["booking_channels_mentioned"]

def test_live_provider_inspects_result_page_and_extracts_attributes(monkeypatch):
    import lifestyle_intelligence.researcher.live_web as live_web

    search_html = (
        '<a class="result__a" href="https://venue.example/menu">Venue Menu</a>'
        '<div class="result__snippet">Restaurant in Accra</div>'
    )
    venue_html = (
        "<html><head><title>Venue Menu</title></head><body>"
        "<main>Our food menu: jollof rice GH₵80. "
        "WhatsApp us or call +233 24 123 4567. hello@venue.example</main>"
        "</body></html>"
    )

    def fake_read_url(url):
        if "duckduckgo.com" in url:
            return search_html, url
        return venue_html, url

    monkeypatch.setattr(live_web, "_read_url", fake_read_url)
    monkeypatch.setattr(live_web, "_public_http_url", lambda url: True)

    findings = live_web.LiveWebResearchTool().research(
        "Discover restaurants", "Find restaurants", {"area": "Greater Accra"}
    )
    assert len(findings) == 1
    finding = findings[0]
    assert finding.subject == "Venue Menu"
    assert finding.attributes["menu_page_candidate"] is True
    assert finding.attributes["listed_prices"][0]["listed_price_text"] == "GH₵80"
    assert finding.attributes["phones"] == ["+233 24 123 4567"]
    assert finding.attributes["emails"] == ["hello@venue.example"]
    assert finding.source_url == "https://venue.example/menu"
