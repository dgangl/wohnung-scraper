"""immmo.at: meta search over smaller portals (wohnnet.at, immobilien.nachrichten.at, flatbee, ...).
Results from portals that have their own source here are skipped. Results with an immmo detail
page are completed from it; the others link straight to the original portal and keep the
search-result data (price, size, rooms, teaser text, pictures)."""

import logging
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from scraper import config
from scraper.http_client import HttpClient
from scraper.images import set_gallery
from scraper.models import Listing
from scraper.sources.common import finalize_warm_rent, passes_prefilter
from scraper.text_parsing import (
    add_tag,
    apply_deposit_from_text,
    apply_energy_from_text,
    apply_features,
    parse_number,
)

log = logging.getLogger(__name__)

SOURCE = "immmo"
DETAIL_PREFIX = "https://www.immmo.at/detail/"
COVERED_HOSTS = {
    "www.willhaben.at",
    "www.immobilienscout24.at",
    "www.immowelt.at",
    "www.weekend.at",
    "www.dibeo.at",
    "www.lawog.at",
}
_IMAGE = re.compile(r"https://static\.immmo\.at/ccf/\d+/\d+/([0-9a-f]{32}\.(?:jpe?g|png|webp))")
LARGE_IMAGE = "https://static.immmo.at/ccf/1600/1200/{name}"
_DETAILS = re.compile(r"(\d{4})\s+(.+?)\s*/\s*([\d.,]+)\s*m²(?:\s*/\s*([\d.,]+)\s*Zimmer)?")
_DESCRIPTION = re.compile(r"Beschreibung</h4>(.*?)(?:<h4|</section|<div class=\"(?:contact|map))", re.S)


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.IMMMO_SEARCHES:
        for page in range(1, config.MAX_PAGES_PER_SEARCH + 1):
            html = http.get_html(search_url if page == 1 else f"{search_url}/{page}")
            results = parse_search_page(html)
            for listing in results:
                if passes_prefilter(listing.rooms, listing.area_m2, listing.rent_without_heating):
                    listings[listing.source_id] = listing
            if not html or f"{search_url.rsplit('/', 1)[-1]}/{page + 1}\"" not in html:
                break
    log.info("immmo: %d candidates", len(listings))
    for listing in listings.values():
        html = http.get_detail_html(listing.url) if listing.url.startswith(DETAIL_PREFIX) else None
        if html:
            apply_detail_page(listing, html)
    return list(listings.values())


def parse_search_page(html: Optional[str]) -> List[Listing]:
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    results = []
    for item in soup.select("li.wrapper-result"):
        listing = _from_result(item)
        if listing:
            results.append(listing)
    return results


def _from_result(item) -> Optional[Listing]:
    host = (item.get("data-hostname") or "").rstrip("/")
    link = item.select_one("p.result-link a")
    if host in COVERED_HOSTS or not link:
        return None
    listing = Listing(
        source=SOURCE,
        source_id=item.get("data-realestateuid") or "",
        url=link.get("href") or "",
        title=link.get_text(" ", strip=True),
        rent_without_heating=parse_number(_text(item, "p.price")),
    )
    if not listing.source_id or not listing.url.startswith("https://"):
        return None
    details = _DETAILS.search(_text(item, "p.result-details"))
    if details:
        listing.zip_code, listing.city = details.group(1), details.group(2)
        listing.area_m2 = parse_number(details.group(3))
        listing.rooms = parse_number(details.group(4))
    add_tag(listing, f"via {host.removeprefix('www.')}")
    teaser = max((paragraph.get_text(" ", strip=True) for paragraph in item.select("p")), key=len, default="")
    listing.description = teaser.removesuffix("[Mehr]").strip() or None
    text = item.get_text(" ", strip=True)
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    finalize_warm_rent(listing, text)
    apply_deposit_from_text(listing, text)
    _apply_images(listing, str(item))
    return listing


def _text(element, selector: str) -> str:
    found = element.select_one(selector)
    return found.get_text(" ", strip=True) if found else ""


def apply_detail_page(listing: Listing, html: str) -> None:
    match = _DESCRIPTION.search(html)
    if match:
        listing.description = BeautifulSoup(match.group(1), "html.parser").get_text(" ", strip=True) or None
    listing.warm_rent, listing.heating_cost, listing.warm_rent_estimated = None, None, False
    text = listing.description or ""
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    finalize_warm_rent(listing, text)
    apply_deposit_from_text(listing, text)
    _apply_images(listing, html)


def _apply_images(listing: Listing, html: str) -> None:
    names = list(dict.fromkeys(_IMAGE.findall(html)))
    if names:
        set_gallery(listing, ((LARGE_IMAGE.format(name=name), False) for name in names))
