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
