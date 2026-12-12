"""Dated Ghana inventory. Only descriptive place records are searchable on import.

No reviewer is impersonated. The linked source claims enter the regular review
queue. Import is explicit, transactional and repeatable, including after archival.
"""

import json
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text

from lifestyle_intelligence.api import _normalize_entity_name, _queue_entity_index
from lifestyle_intelligence.db import SessionLocal, init_db
from lifestyle_intelligence.models import (
    EntityClaimLink,
    ExtractedClaim,
    KnowledgeEntity,
    Menu,
    MenuItem,
    SourceObservation,
)

CHECKED = datetime(2026, 12, 12, tzinfo=timezone.utc)
BOARD = "https://gmmb.gov.gh/"
MUSEUMS = BOARD + "museums/"
FORTS = BOARD + "forts-and-castles/"
MENU_URL = "https://bukarestaurant.com/files/buka-food-drinks-menu.pdf#page=1"
# Minor units, listed specials only. No inference of availability or tax-inclusive total.
SPECIALS = [
    ("Monday", "Okro Stew", 13000),
    ("Monday", "Toolo Beefy Jollof", 15000),
    ("Tuesday", "Seafood Okro Soup", 18000),
    ("Tuesday", "Tatale & Aboboi", 10000),
    ("Wednesday", "Angwamo", 12500),
    ("Thursday", "Garden Egg Stew", 12000),
    ("Friday", "Tuo Zaafi", 12500),
    ("Friday", "Goat Jollof", 17500),
]
# Stable key, name, type, locality, area, short factual abstract and public sources.
PLACES = [
    (
        "buka-osu",
        "Buka Restaurant & Bar",
        "restaurant",
        "Accra",
        "Osu",
        "West African cooking on 10th Street, with Ghanaian dishes and regional specials.",
        ["https://bukarestaurant.com/"],
    ),
    (
        "bistro-labone",
        "Bistro 22",
        "restaurant",
        "Accra",
        "Labone",
        "Terrace and indoor dining with grilled fish, seafood pasta, steaks and cocktails.",
        ["https://www.bistro-22.com/"],
    ),
    (
        "azmera",
        "Azmera Restaurant",
        "restaurant",
        "Accra",
        "Roman Ridge",
        "Traditional Ghanaian buffet on Arku Korsah Road.",
        ["https://www.azmerarestaurant.com/", "https://www.azmerarestaurant.com/contact-us/"],
    ),
    (
        "zen-labone",
        "Zen Garden",
        "restaurant",
        "Accra",
        "Labone",
        "Restaurant and live music venue featuring bands and individual performers.",
        ["https://zengardengh.com/"],
    ),
    (
        "santoku",
        "Santoku",
        "restaurant",
        "Accra",
        "",
        "Contemporary Japanese and Asian fusion dining with small plates, noodles and soups.",
        ["https://www.yoloxperiences.com/santoku"],
    ),
    (
        "polo",
        "Polo Club Restaurant & Lounge",
        "restaurant",
        "Accra",
        "",
        "International dining and sushi on Airport Bypass Road, with a private dining room.",
        ["https://www.poloclubrestaurant.com/"],
    ),
    (
        "national",
        "National Museum of Ghana",
        "museum",
        "Accra",
        "",
        "Ghanaian history, textiles, musical instruments, painting and a sculpture garden on Barnes Road.",
        [BOARD + "the-national-museum-accra-1957/"],
    ),
    (
        "science",
        "Museum of Science and Technology",
        "museum",
        "Accra",
        "",
        "Exhibits on Ghana’s scientific and technological development.",
        [MUSEUMS],
    ),
    (
        "kfort",
        "Kumasi Fort and Military Museum",
        "museum",
        "Kumasi",
        "",
        "Historical photographs, portraits and medals tracing Ghana’s military history.",
        [BOARD + "kumasi-fort-and-military-museum/"],
    ),
    (
        "manhyia",
        "Manhyia Palace Museum",
        "museum",
        "Kumasi",
        "",
        "Asante royal history and the story of artefacts returned to the palace on loan.",
        [
            MUSEUMS,
            "https://manhyiapalacemuseum.org/what-to-expect-when-manhyia-museum-reopens-tomorrow/",
        ],
    ),
    (
        "cape-castle",
        "Cape Coast Castle Museum",
        "museum",
        "Cape Coast",
        "",
        "Central Region history and exhibitions on the transatlantic slave trade, with route maps.",
        [BOARD + "the-cape-coast-castle-museum-1974/"],
    ),
    (
        "elmina",
        "Elmina Castle Museum",
        "museum",
        "Elmina",
        "",
        "St George’s Castle history and local heritage through textiles, ceramics and photographs.",
        [BOARD + "st-georges-castle-elmina-castle-museum-1997/"],
    ),
    (
        "volta",
        "Volta Regional Museum",
        "museum",
        "Ho",
        "",
        "The history and cultural traditions of the Volta Region.",
        [MUSEUMS],
    ),
    (
        "upper-east",
        "Upper East Regional Museum",
        "museum",
        "Bolgatanga",
        "",
        "Regional heritage and traditions of Ghana’s Upper East Region.",
        [MUSEUMS],
    ),
    (
        "ussher",
        "Ussher Fort Museum",
        "museum",
        "Accra",
        "Ussher Town",
        "An Accra fort museum with exhibitions on the history of the slave trade.",
        [MUSEUMS, FORTS],
    ),
    (
        "apollonia",
        "Fort Apollonia Museum",
        "museum",
        "Beyin",
        "",
        "A museum of Nzema history and culture in a coastal fort.",
        [MUSEUMS, FORTS],
    ),
    (
        "wli",
        "Wli Waterfalls",
        "nature",
        "Wli",
        "",
        "Walk through the Agumatsa Wildlife Sanctuary to the lower falls or hike to the upper falls.",
        ["https://visitghana.com/wli-waterfalls/"],
    ),
    (
        "tsenku",
        "Tsenku Waterfall",
        "nature",
        "Dodowa",
        "",
        "A forest waterfall also known as Chenku, with a rocky stream and a natural pool.",
        ["https://visitghana.com/tsenku-fall/"],
    ),
    (
        "kakum",
        "Kakum National Park",
        "nature",
        "",
        "Assin Attandanso Reserve",
        "Rainforest canopy walkway, guided forest trails and birdwatching in the Central Region.",
        ["https://visitghana.com/kakum-national-park/"],
    ),
    (
        "james",
        "James Fort",
        "heritage",
        "Accra",
        "Jamestown",
        "National monument in Jamestown on Accra’s coast.",
        [FORTS],
    ),
    (
        "christiansborg",
        "Christiansborg Castle",
        "heritage",
        "Accra",
        "Osu",
        "Historic castle listed as a national monument in Osu.",
        [FORTS],
    ),
    (
        "metal-cross",
        "Fort Metal Cross",
        "heritage",
        "Dixcove",
        "",
        "A coastal fort listed as a national monument in the Western Region.",
        [FORTS],
    ),
    (
        "hope",
        "Fort Good Hope",
        "heritage",
        "Senya Beraku",
        "",
        "National monument on the Central Region coast at Senya Beraku.",
        [FORTS],
    ),
    (
        "patience",
        "Fort Patience",
        "heritage",
        "Apam",
        "",
        "Historic fort in Apam listed as a national monument in the Central Region.",
        [FORTS],
    ),
]


def identifier(key):
    return str(uuid5(NAMESPACE_URL, "urn:gli:ghana:" + key))


def observation(session, url):
    key = identifier("source:" + url + ":" + CHECKED.date().isoformat())
    row = session.get(SourceObservation, key)
    if not row:
        row = SourceObservation(
            id=key,
            source_url=url,
            observed_at=CHECKED,
            source_type="pdf" if url == MENU_URL else "webpage",
            source_metadata={"collector": "ghana_inventory", "precision": "day"},
        )
        session.add(row)
        session.flush()
    return row


def load_inventory(session):
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(92714262)"))
    stats = {"created": 0, "existing": 0, "conflicts": [], "listed_items": 0}
    for key, name, kind, city, area, description, urls in PLACES:
        eid = identifier(key)
        if session.get(KnowledgeEntity, eid):
            stats["existing"] += 1
            continue
        normalized = _normalize_entity_name(name)
        if session.scalar(
            select(KnowledgeEntity.id).where(KnowledgeEntity.normalized_name == normalized)
        ):
            stats["conflicts"].append(name)
            continue
        location = {"country": "Ghana"}
        if city:
            location["city"] = city
        if area:
            location["area"] = area
        obs = [observation(session, u) for u in urls]
        claim = ExtractedClaim(
            id=identifier(key + ":profile"),
            observation_id=obs[0].id,
            subject=name,
            claim_type="place_profile",
            value={"description": description, "location": location, "sources": urls},
        )
        entity = KnowledgeEntity(
            id=eid,
            entity_type=kind,
            canonical_name=name,
            normalized_name=normalized,
            description=description,
            location=location,
            attributes={
                "inventory": "ghana-2026-12-12",
                "profile_claim_id": claim.id,
                "sources": urls,
                "source_date": CHECKED.date().isoformat(),
                "review": "needs_review",
            },
        )
        session.add_all([claim, entity])
        session.flush()
        session.add(EntityClaimLink(entity_id=eid, claim_id=claim.id))
        if key == "buka-osu":
            source = observation(session, MENU_URL)
            menu = Menu(
                entity_id=eid,
                title="Weekly specials · listed prices before taxes and levies",
                source_observation_id=source.id,
                status="unverified",
            )
            session.add(menu)
            session.flush()
            for day, dish, price in SPECIALS:
                session.add(
                    MenuItem(
                        menu_id=menu.id,
                        name=dish,
                        description=f"{day} special. Taxes and levies excluded.",
                        category=day,
                        price_minor=price,
                        currency="GHS",
                        source_observation_id=source.id,
                        observed_at=CHECKED,
                        availability="unknown",
                    )
                )
                stats["listed_items"] += 1
        _queue_entity_index(session, eid)
        stats["created"] += 1
    session.flush()
    return stats


def main():
    init_db()
    with SessionLocal.begin() as session:
        stats = load_inventory(session)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
