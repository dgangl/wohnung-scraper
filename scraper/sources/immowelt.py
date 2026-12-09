"""immowelt.at: search results only. Detail pages sit behind a bot wall (DataDome), so
heating, HWB and deposit come from the description text where the advertiser wrote them."""

import json
import logging
import re
from typing import Dict, List, Optional

import lzstring

from scraper import config
from scraper.http_client import HttpClient
from scraper.images import is_plan, set_gallery
from scraper.models import Listing
from scraper.sources.common import passes_prefilter
from scraper.text_parsing import apply_energy_from_text, apply_features, parse_number

log = logging.getLogger(__name__)

SOURCE = "immowelt"
_FETCHER = re.compile(r'window\["__UFRN_FETCHER__"\]=JSON\.parse\(')


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.IMMOWELT_SEARCHES:
        seen = 0
        for page in range(1, config.MAX_PAGES_PER_SEARCH + 1):
            url = search_url if page == 1 else f"{search_url}?page={page}"
            props = _page_props(http.get_html(url))
            if not props:
                break
            ids = props.get("classifieds") or []
            for classified_id in ids:
                listing = _from_classified((props.get("classifiedsData") or {}).get(classified_id) or {})
                if listing and passes_prefilter(listing.rooms, listing.area_m2, listing.warm_rent):
                    listings[listing.source_id] = listing
            seen += len(ids)
            if not ids or seen >= int(props.get("totalCount") or 0):
                break
    log.info("immowelt: %d candidates", len(listings))
    return list(listings.values())


def _page_props(html: Optional[str]) -> Optional[dict]:
    if not html:
        return None
    match = _FETCHER.search(html)
    if not match:
        return None
    literal, _ = json.JSONDecoder().raw_decode(html[match.end() :])
    fetcher = json.loads(literal)
    compressed = (fetcher.get("data") or {}).get("classified-serp-init-data")
    if not compressed:
        return None
    return json.loads(lzstring.LZString().decompressFromBase64(compressed)).get("pageProps")


def _city(address: dict) -> Optional[str]:
    city, district = address.get("city"), address.get("district")
    if district and district != city:
        return f"{city} {district}" if city else district
    return city


def _fact(classified: dict, fact_type: str) -> Optional[float]:
    for fact in (classified.get("hardFacts") or {}).get("facts") or []:
        if fact.get("type") == fact_type:
            return parse_number(fact.get("splitValue") or fact.get("value"))
    return None


def _from_classified(classified: dict) -> Optional[Listing]:
    raw = classified.get("rawData") or {}
    if not classified.get("id") or raw.get("distributionType") not in (None, "RENT"):
        return None
    address = ((classified.get("location") or {}).get("address")) or {}
    description = (classified.get("mainDescription") or {}).get("description") or ""
    images = (classified.get("gallery") or {}).get("images") or []
    listing = Listing(
        source=SOURCE,
        source_id=classified["id"],
        url=f"https://www.immowelt.at/expose/{classified['id']}",
        title=(classified.get("mainDescription") or {}).get("headline") or "Wohnung",
        rooms=_fact(classified, "numberOfRooms"),
        area_m2=_fact(classified, "livingSpace") or parse_number((raw.get("surface") or {}).get("main")),
        # rawData.price is the advertiser's total rent; whether heating is included varies.
        warm_rent=parse_number(raw.get("price")),
        warm_rent_estimated=True,
        address=address.get("street"),
        zip_code=address.get("zipCode"),
        city=_city(address),
        image=images[0].get("url") if images else None,
        published=(classified.get("metadata") or {}).get("creationDate"),
        description=description[:1500],
    )
    set_gallery(listing, ((image.get("url"), _is_plan_image(image)) for image in images))
    listing.tags.append("Heizkosten evtl. nicht enthalten")
    text = f"{listing.title} {description}"
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    return listing


def _is_plan_image(image: dict) -> bool:
    classification = ((image.get("classification") or {}).get("name") or "").replace("_", " ")
    return is_plan(image.get("description")) or is_plan(classification)
