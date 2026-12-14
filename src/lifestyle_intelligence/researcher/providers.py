"""Bounded discovery requests. Provider credentials never travel to result URLs."""
import json
import re
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler

from langdetect import DetectorFactory, LangDetectException
from langdetect.detector_factory import PROFILES_DIRECTORY


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(request):
    with build_opener(NoRedirect).open(request, timeout=15) as response:
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("Discovery response too large")
    return json.loads(raw)


def tavily(topic, area, token):
    body = {"query": f"{topic[:220]} in {area[:90]}, Ghana official website",
            "topic": "general", "search_depth": "basic", "max_results": 6,
            "include_answer": False, "include_raw_content": False}
    data = fetch(Request("https://api.tavily.com/search", data=json.dumps(body).encode(),
                         headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}))
    return [{"title": x.get("title") or "", "url": x["url"], "snippet": x.get("content") or ""}
            for x in data["results"][:6] if isinstance(x.get("url"),str)]


def osm(topic, area):
    # Search near a named Ghanaian settlement, never interpolate arbitrary Overpass syntax.
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,70}", area) or area.casefold() == "ghana":
        return []
    tags = []
    for terms, key, values in [
        ("food|dining|dish|restaurant|menu|meal|jollof|waakye|seafood|banku|cafe|coffee|pizza|fufu",
         "amenity", "restaurant|cafe|fast_food"),
        ("music|nightlife|bar|pub", "amenity", "bar|pub|nightclub"),
        ("museum|art|gallery|heritage|attraction|experience|hotel", "tourism", "gallery|museum|attraction|hotel"),
        ("outdoor|garden|park", "leisure", "park|garden")]:
        if re.search(r"\b("+terms+r")s?\b",topic,re.I):
            tags.append(f'nwr(around.center:12000)["{key}"~"^({values})$"]["name"]["website"];')
    if not tags:
        return []
    query = ('[out:json][timeout:10];area["ISO3166-1"="GH"][admin_level=2]->.gh;'
             f'node(area.gh)["place"~"^(city|town|village|suburb)$"]["name"="{area.title()}"]->.center;'
             '(' + ''.join(tags) + ');out tags 24;')
    data = fetch(Request("https://overpass-api.de/api/interpreter",
                         data=urlencode({"data":query}).encode(),
                         headers={"User-Agent":"GhanaLifestyleResearchBot/1.0 (+https://github.com/teckedd-code2save/ghana-lifestyle-intelligence)"}))
    if data.get("remark"):
        raise ValueError("Overpass reported incomplete data")
    rows = []
    for element in data["elements"]:
        t = element["tags"]
        url = t["website"].strip()
        if urlparse(url).scheme not in {"http","https"}:
            continue
        rows.append({"title":t["name"], "url":url,
                     "snippet":" ".join(t.get(k,"") for k in ("amenity","leisure","tourism","cuisine","addr:city")),
                     "map_url":f'https://www.openstreetmap.org/{element["type"]}/{int(element["id"])}'})
    return rows[:6]


# Seed one factory before starting concurrent requests. A new detector is used per document.
_factory = DetectorFactory()
_factory.seed = 0
_factory.load_profile(PROFILES_DIRECTORY)


def language(text, declared=""):
    code = declared.lower().replace("_","-").split("-")[0]
    if code in {"tw","ak","gaa","ee","fat","nzi","dag"}:
        return code
    if not re.fullmatch(r"[a-z]{2,3}",code):
        code = ""
    words = re.findall(r"[^\W\d_]+", text[:5000])
    if len(words) >= 7 and sum(map(len,words)) >= 30:
        detector = _factory.create()
        detector.append(" ".join(words))
        try:
            top = detector.get_probabilities()[0]
            if top.prob >= .90:
                return top.lang
        except (LangDetectException, IndexError):
            pass
    return code or "und"


def accepted(code):
    return code in {"en","und","tw","ak","gaa","ee","fat","nzi","dag"}
