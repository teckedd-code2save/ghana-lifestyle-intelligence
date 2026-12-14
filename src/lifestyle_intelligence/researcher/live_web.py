"""Free public-web discovery and page inspection for Ghana lifestyle research."""
from __future__ import annotations

import os
import ipaddress
from lifestyle_intelligence.researcher import providers
import json
from decimal import Decimal, InvalidOperation
from html import escape
from xml.etree import ElementTree
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lifestyle_intelligence.researcher.tools import Finding

USER_AGENT = "GhanaLifestyleResearchBot/0.1 (+https://github.com/teckedd-code2save/ghana-lifestyle-intelligence)"
MAX_BYTES = 1_000_000
TIMEOUT_SECONDS = 12


def _public_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        return bool(addresses) and all(
            ipaddress.ip_address(item[4][0].split("%")[0]).is_global for item in addresses
        )
    except (OSError, ValueError):
        return False


class _SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public_http_url(newurl):
            raise HTTPError(newurl, code, "Redirect target rejected", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_url(url: str) -> tuple[str, str]:
    if not _public_http_url(url):
        raise ValueError("URL is not a public HTTP(S) address")
    opener = build_opener(_SafeRedirect)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html, application/rss+xml, application/pdf", "Accept-Language": "en-GH,en;q=0.9"})
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        content_type = response.headers.get("Content-Type", "")
        if not any(kind in content_type for kind in ("text/html", "text/plain", "application/pdf", "application/rss+xml", "application/xml", "text/xml")):
            raise ValueError(f"Unsupported content type: {content_type}")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            if "application/pdf" in content_type:
                raise ValueError("PDF exceeds research byte limit")
            raw = raw[:MAX_BYTES]
        if "application/pdf" in content_type:
            if len(raw) > MAX_BYTES:
                raise ValueError("PDF exceeds research byte limit")
            from lifestyle_intelligence.ingest_media import extract
            _, transcript = extract(raw)
            return "<main>" + escape(transcript) + "</main>", response.geturl()
        charset = response.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace"), response.geturl()


class _SearchParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._anchor: dict[str, str] | None = None
        self._snippet = False
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "")
        if tag == "a" and "result__a" in classes:
            self._anchor = {"url": attrs.get("href", ""), "title": ""}
            self._text = []
        elif "result__snippet" in classes:
            self._snippet = True
            self._text = []

    def handle_data(self, data):
        if self._anchor is not None:
            self._text.append(data)
        elif self._snippet:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor is not None:
            self._anchor["title"] = " ".join(" ".join(self._text).split())
            self.results.append(self._anchor)
            self._anchor = None
            self._text = []
        elif self._snippet and tag in {"a", "div", "td"}:
            if self.results and not self.results[-1].get("snippet"):
                self.results[-1]["snippet"] = " ".join(" ".join(self._text).split())
            self._snippet = False
            self._text = []


class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "header", "footer", "nav"}

    def __init__(self):
        super().__init__()
        self.language = ""
        self.schema_text = None
        self.schema = []
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""
        self.in_title = False
        self.links: list[dict[str, str]] = []
        self._link: dict[str, str] | None = None
        self.fields = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and (attrs.get("type") or "").lower() == "application/ld+json":
            self.schema_text = []
        if tag == "html":
            self.language = (attrs.get("lang") or "").lower().split("-")[0]
        if tag in self.SKIP:
            self.skip_depth += 1
        if tag in {"input", "textarea", "select"} and attrs.get("type") not in {"hidden", "submit", "button"}:
            self.fields.append({"name": attrs.get("name", ""), "label": attrs.get("placeholder") or attrs.get("aria-label") or attrs.get("name", ""), "type": attrs.get("type", tag), "required": "required" in attrs})
        if tag == "title":
            self.in_title = True
        if tag == "a" and attrs.get("href"):
            self._link = {"url": attrs["href"], "text": ""}

    def handle_endtag(self, tag):
        if tag == "script" and self.schema_text is not None:
            try:
                self.schema.append(json.loads("".join(self.schema_text)))
            except (ValueError, RecursionError):
                pass
            self.schema_text = None
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self.in_title = False
        if tag == "a" and self._link is not None:
            self.links.append(self._link)
            self._link = None

    def handle_data(self, data):
        if self.schema_text is not None:
            self.schema_text.append(data)
            return
        text = " ".join(data.split())
        if not text:
            return
        if self.in_title:
            self.title += text + " "
        if self._link is not None:
            self._link["text"] += text + " "
        if not self.skip_depth:
            self.parts.append(text)


def _unwrap_result_url(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    if "duckduckgo.com" in (parsed.hostname or ""):
        return parse_qs(parsed.query).get("uddg", [url])[0]
    return url


def enrich(attrs, parser, url):
    """Read publisher supplied structured data. Keep candidates separate from decisions."""
    stack = list(parser.schema)
    seen = {(x["name"].casefold(), x["price_minor"]) for x in attrs["menu_items"]}
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        if not isinstance(node, dict):
            continue
        stack.extend(node.values())
        name = node.get("name")
        if not isinstance(name, str) or not 2 <= len(name.strip()) <= 240:
            continue
        kind = str(node.get("@type", ""))
        if kind in ("Restaurant", "CafeOrCoffeeShop", "Museum", "TouristAttraction", "Hotel", "LocalBusiness"):
            attrs.setdefault("place_name", name.strip())
            attrs.setdefault("category", {"CafeOrCoffeeShop":"cafe","TouristAttraction":"other","LocalBusiness":"other"}.get(kind,kind.lower()))
            address = node.get("address")
            if isinstance(address, dict) and isinstance(address.get("addressLocality"), str):
                attrs.setdefault("city", address["addressLocality"][:100])
        if kind != "MenuItem" or len(attrs["menu_items"]) >= 60:
            continue
        offer = node.get("offers") or {}
        if isinstance(offer, list):
            offer = next((o for o in offer if isinstance(o, dict)), {})
        amount = None
        if isinstance(offer,dict) and offer.get("priceCurrency") == "GHS" and re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", str(offer.get("price"))):
            amount = int(Decimal(str(offer["price"])) * 100)
        key = (name.strip().casefold(),amount)
        if key not in seen:
            attrs["menu_items"].append({"name":name.strip(), "price_minor":amount,"currency":"GHS",
                                        "review":"needs_review","source_url":url,"evidence":"Schema.org MenuItem"})
            seen.add(key)


def relevant_source(title: str, text: str, url: str, goal: str, scope: dict) -> bool:
    """Require geographic and topical support for newly discovered sources."""
    host = (urlparse(url).hostname or "").removeprefix("www.")
    known = {(urlparse(u).hostname or "").removeprefix("www.")
             for u in scope.get("source_urls", []) if isinstance(u, str)}
    if not scope.get("_language_checked") and not providers.accepted(providers.language(text)):
        return False
    content = (title + " " + text).casefold()
    area = str(scope.get("area") or "Ghana").casefold()
    geography = [w for w in re.findall(r"[a-z]{3,}", area)
                 if w not in {"greater", "region", "area", "near"}]
    if host not in known and "ghana" not in content and not any(re.search(r"\b"+w+r"\b", content) for w in geography):
        return False
    stop = {"research", "find", "discover", "collect", "investigate", "information",
            "about", "with", "and", "the", "for", "ghana", "accra"}
    terms = {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", goal.casefold()) if w not in stop}
    words = {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", content)}
    related = {"food": {"seafood", "dining", "dish", "restaurant", "menu", "cuisine"},
               "dining": {"food", "restaurant", "menu", "cuisine"},
               "restaurant": {"food", "dining", "menu", "cuisine"},
               "experience": {"activity", "museum", "park", "tour", "attraction", "music"},
               "booking": {"reservation", "reserve", "book"}}
    expanded = terms | {word for term in terms for word in related.get(term, set())}
    return bool(expanded & words) or (not terms and host in known)


class LiveWebResearchTool:
    """Search public web results, inspect pages and extract candidate operational facts."""

    name = "ghana_web"

    def __init__(self, max_results: int = 6):
        self.max_results = max(1, min(max_results, 10))
        self.errors = []

    @staticmethod
    def _extract_attributes(text: str, links: list[dict[str, str]], base_url: str) -> dict:
        emails = sorted(set(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)))
        phones = sorted(set(re.findall(r"(?:\+233|0)\s?\d(?:[\s-]?\d){8,9}", text)))
        price_pattern = re.compile(
            r"(?:GH₵|GH¢|GHS|₵)\s?\d{1,5}(?:[.,]\d{2})?|\b\d{1,5}\s?(?:GHS|cedis?)\b",
            re.I,
        )
        prices = []
        for match in price_pattern.finditer(text):
            start, end = max(0, match.start() - 90), min(len(text), match.end() + 50)
            prices.append({"listed_price_text": match.group(0), "context": text[start:end]})

        # Extract only an explicit product pattern, with price bounded by an
        # adjacent add-to-cart control. Keep every item a candidate.
        candidates = []
        pattern = re.compile(r"(?:^|(?<=Add to cart))\s*(?:XPress Specials\s*)?(.{2,120}?)\s*(?:GH₵|GH¢|GHS|₵)\s*(\d{1,5}(?:[.,]\d{2})?)\s*(?=Add to cart)", re.I)
        for match in pattern.finditer(re.sub(r"^.*?(?=XPress Specials\s)", "", text, count=1, flags=re.I)):
            name = match.group(1).strip(" -–:|")
            if len(name.split()) > 16:
                continue
            try:
                amount = int(Decimal(match.group(2).replace(",", ".")) * 100)
            except InvalidOperation:
                continue
            candidates.append({"name":name,"price_minor":amount,"currency":"GHS",
                               "source_url":base_url,"review":"needs_review",
                               "evidence":match.group(0).strip()})
        booking_links = []
        menu_links = []
        experience_links = []
        seen_links = set()
        for link in links:
            target = link.get("url", "").strip()
            label = link.get("text", "").strip()
            absolute = urljoin(base_url, target)
            if not target or target == "#" or absolute.rstrip("/") in seen_links:
                continue
            seen_links.add(absolute.rstrip("/"))
            lowered = (urlparse(target).path + " " + label).lower()
            for keys, bucket in [(("menu", ".pdf", "food", "drink"), menu_links), (("event", "experience", "activit", "tour"), experience_links)]:
                if any(word in lowered for word in keys):
                    absolute = urljoin(base_url, target)
                    if _public_http_url(absolute):
                        bucket.append({"label": label[:160], "url": absolute})
            if re.search(r"(?:^|[^a-z])(book(?:ing|ings)?|reserv(?:e|ation|ations)?|order(?:ing)?|whatsapp)(?:[^a-z]|$)|wa\.me/", lowered):
                target = urljoin(base_url, target)
                if _public_http_url(target):
                    booking_links.append({"label": label[:160], "url": target})

        lowered_text = text.lower()
        channels = []
        if "whatsapp" in lowered_text or "wa.me" in lowered_text:
            channels.append("whatsapp")
        if phones or any(word in lowered_text for word in ("call us", "call to book", "telephone")):
            channels.append("phone")
        if emails or "mailto:" in lowered_text:
            channels.append("email")
        if booking_links or any(word in lowered_text for word in ("book now", "reservations", "make a reservation")):
            channels.append("website")
        return {
            "menu_items": candidates[:60],
            "menu_links": menu_links[:12],
            "experience_links": experience_links[:12],
            "emails": emails,
            "phones": phones,
            "listed_prices": prices[:40],
            "booking_links": booking_links[:20],
            "booking_channels_mentioned": channels,
            "menu_page_candidate": any(word in lowered_text for word in ("menu", "food menu", "drinks menu")),
        }

    def _research_query(self, goal_title: str, description: str, scope: dict) -> list[Finding]:
        area = str(scope.get("area") or "Ghana")
        topic = str(scope.get("topic") or goal_title)
        topic = re.sub(r"^(research|find|discover|collect|investigate)\b[\s:]*", "", topic, flags=re.I)
        query = f'"{area}" {topic[:180]}' + (" Ghana" if area.casefold() != "ghana" else "")
        search_url = "https://html.duckduckgo.com/html/?kl=wt-wt&q=" + quote_plus(query)
        parser = _SearchParser()
        provider = scope.get("_provider", "DuckDuckGo")
        if provider == "Tavily":
            parser.results = providers.tavily(topic, area, os.environ["TAVILY_API_KEY"])
        elif provider == "OpenStreetMap":
            parser.results = providers.osm(topic, area)
        if provider in ("Tavily", "OpenStreetMap") and not parser.results:
            return []
        try:
            if not parser.results:
                html, _ = _read_url(search_url)
                parser.feed(html)
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as error:
            self.errors.append(f"Discovery unavailable: {str(error)[:120]}")
        if not parser.results:
            # Independent discovery provider, with the same public-address checks.
            try:
                provider = "Bing RSS"
                xml, _ = _read_url("https://www.bing.com/search?format=rss&cc=GH&setlang=en&mkt=en-GH&q=" + quote_plus(query))
                root = ElementTree.fromstring(xml)
                parser.results = [{"url": item.findtext("link") or "",
                                   "title": item.findtext("title") or "",
                                   "snippet": item.findtext("description") or ""}
                                  for item in root.findall(".//item")]
            except (HTTPError, URLError, TimeoutError, ValueError, OSError, ElementTree.ParseError) as error:
                self.errors.append(f"Secondary discovery unavailable: {str(error)[:120]}")
        if not parser.results:
            raise RuntimeError("Neither discovery provider returned usable results")

        findings: list[Finding] = []
        seen: set[str] = set()
        for result in parser.results[:10]:
            url = _unwrap_result_url(result.get("url", ""))
            if not url or url in seen or not _public_http_url(url):
                continue
            seen.add(url)
            title = result.get("title") or urlparse(url).netloc
            snippet = result.get("snippet", "")
            inspected = ""
            declared = ""
            attributes = self._extract_attributes(snippet, [], url)
            try:
                page, final_url = _read_url(url)
                page_parser = _TextParser()
                page_parser.feed(page)
                inspected = " ".join(page_parser.parts)[:12000]
                declared = page_parser.language
                title = page_parser.title.strip() or title
                url = final_url
                attributes = self._extract_attributes(inspected, page_parser.links, final_url)
                enrich(attributes,page_parser,final_url)
                attributes["form_fields"] = page_parser.fields[:40]
                attributes["page_inspected"] = True
                attributes["research_query"] = query
            except (HTTPError, URLError, TimeoutError, ValueError, OSError):
                pass

            excerpt = inspected or snippet
            if not excerpt:
                continue
            code = providers.language(excerpt, declared)
            if not providers.accepted(code):
                self.errors.append(f"{provider} skipped language {code}")
                continue
            attributes.update(provider=provider, language=code)
            if result.get("map_url"):
                attributes["map_url"] = result["map_url"]
                if not inspected:
                    continue
            if not relevant_source(title, excerpt + " " + snippet, url, goal_title, {**scope,"_language_checked":True}):
                self.errors.append(f"Excluded unrelated discovery result: {url}")
                continue
            findings.append(Finding(
                subject=title[:300],
                finding_type="web_research",
                content=(
                    f"Research goal: {goal_title}. Area: {area}. "
                    f"Page inspection: {'successful' if inspected else 'search snippet only'}. "
                    f"Extracted text: {excerpt}"
                ),
                source_url=url,
                confidence=0.45 if inspected else 0.25,
                attributes=attributes,
            ))
            if len(findings) >= self.max_results:
                break
        return findings

    def research(self, goal_title: str, description: str, scope: dict) -> list[Finding]:
        """Fan out across subjects, then inspect actionable links within a bounded budget."""
        self.errors = []
        dimensions = ["", "official website menus food dishes prices", "reservation booking contact opening hours", "experiences events activities"]
        tasks = [dict(scope, topic=f"{scope.get('topic') or goal_title} {dimension}") for dimension in dimensions]
        if scope.get("_multi_provider"):
            tasks.insert(0,dict(scope, _provider="OpenStreetMap"))
            if os.getenv("TAVILY_API_KEY"):
                tasks.insert(0,dict(scope, _provider="Tavily"))
        def discover(task):
            try:
                return self._research_query(goal_title, description, task)
            except Exception as error:
                self.errors.append(f"{task.get('_provider', 'Web discovery')} failed ({type(error).__name__})")
                return []
        with ThreadPoolExecutor(max_workers=3) as pool:
            groups = [] if scope.get("targeted") and scope.get("source_urls") else list(pool.map(discover, tasks))
        unique = {}
        for group in groups:
            for finding in group:
                unique.setdefault(finding.source_url, finding)
        # Explicit source URLs allow refresh even when the search provider is unavailable.
        candidates = [(u, goal_title) for u in scope.get("source_urls", [])[:12] if isinstance(u, str)]
        for finding in list(unique.values()):
            for kind in ("menu_links", "booking_links", "experience_links"):
                candidates.extend((x["url"], x.get("label") or finding.subject) for x in finding.attributes.get(kind, [])[:2])
        trusted = {urlparse(u).hostname for u in [*unique, *scope.get("source_urls", [])] if isinstance(u, str)}
        def inspect(item):
            url, label = item
            if url in unique:
                return None
            try:
                html, final = _read_url(url)
                parser = _TextParser()
                parser.feed(html)
                text = " ".join(parser.parts)[:12000]
                code = providers.language(text, parser.language)
                if not text or not providers.accepted(code):
                    self.errors.append(f"Skipped empty page or language {code}")
                    return None
                if url in scope.get("source_urls", []) and not scope.get("targeted") and not relevant_source(parser.title, text, final, goal_title, {**scope,"_language_checked":True}):
                    return None
                if urlparse(final).hostname not in trusted and not relevant_source(parser.title, text, final, goal_title, {**scope,"_language_checked":True}):
                    return None
                attrs = self._extract_attributes(text, parser.links, final)
                enrich(attrs,parser,final)
                attrs.update(provider="Direct website" if url in scope.get("source_urls", []) else "Linked page", language=code, page_inspected=True, form_fields=parser.fields[:40], research_query=goal_title)
                return Finding(subject=(parser.title.strip() or label)[:300], finding_type="web_research", content=text, source_url=final, confidence=0.45, attributes=attrs)
            except (HTTPError, URLError, TimeoutError, ValueError, OSError) as error:
                self.errors.append(f"{url}: {str(error)[:120]}")
        with ThreadPoolExecutor(max_workers=3) as pool:
            for finding in pool.map(inspect, list(dict.fromkeys(candidates))[:12]):
                if finding:
                    unique.setdefault(finding.source_url, finding)
        # Follow links discovered on seeded homepages too, within a second bounded wave.
        trusted.update(urlparse(u).hostname for u in unique)
        followups = []
        for finding in list(unique.values()):
            for kind in ("menu_links", "booking_links", "experience_links"):
                followups.extend((x["url"], x.get("label") or finding.subject)
                                 for x in finding.attributes.get(kind, [])[:2]
                                 if x["url"] not in unique)
        with ThreadPoolExecutor(max_workers=3) as pool:
            for finding in pool.map(inspect, list(dict.fromkeys(followups))[:12]):
                if finding:
                    unique.setdefault(finding.source_url, finding)
        if not unique:
            raise RuntimeError("Research produced no usable sources. " + "; ".join(self.errors[:3]))
        return list(unique.values())[:36]
