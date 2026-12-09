"""weekend.at: district landing pages, then each detail page. Agencies and non-profit
developers (WAG, Lebensräume, ...) publish here through justimmo, so this covers
many Genossenschaft flats that are not on the big portals."""

import json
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
    apply_commission_text,
    apply_energy_from_text,
    apply_features,
    months_to_amount,
    parse_number,
)

log = logging.getLogger(__name__)

SOURCE = "weekend"
BASE_URL = "https://www.weekend.at"
_ADDRESS = re.compile(r"^(\d{4})\s+([^/]+)")
_GALLERY = re.compile(r"id=\"(gallery-item-holder|plans-gallery-item-holder)\"\s+data-gallery-items='(\[.*?\])'", re.S)
_DESCRIPTION_END = ("Pläne", "Lagebeschreibung", "In der Umgebung", "Anbieter kontaktieren")
_RENT_LABELS = ("Bruttomiete", "Gesamtmiete", "Miete")


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.WEEKEND_SEARCHES:
        for page in range(1, config.MAX_PAGES_PER_SEARCH + 1):
            html = http.get_html(search_url if page == 1 else f"{search_url}?p={page}")
            cards = parse_search_page(html)
            for listing in cards:
                if passes_prefilter(listing.rooms, listing.area_m2, listing.rent_without_heating):
                    listings[listing.source_id] = listing
            if not cards or f"?p={page + 1}" not in (html or ""):
                break
    log.info("weekend: %d candidates", len(listings))
    for listing in listings.values():
        html = http.get_detail_html(listing.url)
        if html:
            apply_detail_page(listing, html)
    return list(listings.values())


def parse_search_page(html: Optional[str]) -> List[Listing]:
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    return [listing for listing in (_from_card(card) for card in soup.select("a.realty")) if listing]


def _from_card(card) -> Optional[Listing]:
    href = card.get("href") or ""
    source_id = href.rstrip("/").rsplit("/", 1)[-1]
    if not source_id:
        return None
    title = card.select_one(".mn--realty-title")
    listing = Listing(
        source=SOURCE,
        source_id=source_id,
        url=BASE_URL + href if href.startswith("/") else href,
        title=title.get_text(" ", strip=True) if title else "",
    )
    _apply_address(listing, card.select_one(".mn--realty-address"))
    for value in card.select(".mn--realty-data-value"):
        label = value.find_next_sibling(class_="mn--realty-data-label")
        _apply_fact(listing, label.get_text(strip=True) if label else "", value.get_text(" ", strip=True))
    image = card.select_one("img")
    if image and image.get("src"):
        listing.image = _absolute(image["src"])
    return listing


def _apply_address(listing: Listing, element) -> None:
    match = _ADDRESS.match(element.get_text(" ", strip=True)) if element else None
    if match:
        listing.zip_code, listing.city = match.group(1), match.group(2).strip()


def _apply_fact(listing: Listing, label: str, value: str) -> None:
    lowered = label.lower()
    if lowered == "wohnfläche":
        listing.area_m2 = parse_number(value)
    elif lowered == "zimmer":
        listing.rooms = parse_number(value)
    elif label in _RENT_LABELS and listing.rent_without_heating is None:
        listing.rent_without_heating = parse_number(value)


def apply_detail_page(listing: Listing, html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    facts = {
        item.select_one(".list-label").get_text(strip=True): item.select_one(".list-value").get_text(" ", strip=True)
        for item in soup.select("li.list-group-item")
        if item.select_one(".list-label") and item.select_one(".list-value")
    }
    tags = [tag.get_text(" ", strip=True) for tag in soup.select("li.mn--detail-tag")]
    title = soup.select_one("h1.mn--detail-title")
    if title:
        listing.title = title.get_text(" ", strip=True)
    _apply_address(listing, soup.select_one(".mn--detail-sub-title"))

    for label in _RENT_LABELS:
        if facts.get(label):
            listing.rent_without_heating = parse_number(facts[label])
            break
    listing.heating_cost = parse_number(facts.get("Heizkosten"))
    listing.area_m2 = parse_number(facts.get("Wohnfläche")) or listing.area_m2
    listing.rooms = parse_number(facts.get("Zimmer")) or listing.rooms
    listing.hwb = parse_number(facts.get("Heizwärmebedarf"))
    listing.hwb_class = facts.get("Heizwärmeklasse") or None
    listing.fgee = parse_number(facts.get("fGEE"))
    listing.available = facts.get("Beziehbar") or None
    deposit = facts.get("Kaution")
    listing.deposit = months_to_amount(deposit, listing.rent_without_heating) or parse_number(deposit)
    apply_commission_text(listing, facts.get("Provision"))

    listing.description = _description(soup)
    text = " ".join([listing.description or "", " ".join(tags), " ".join(f"{k} {v}" for k, v in facts.items())])
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    finalize_warm_rent(listing, text)
    _apply_gallery(listing, html)


def _description(soup) -> Optional[str]:
    lines = soup.get_text("\n", strip=True).split("\n")
    if "Beschreibung" not in lines:
        return None
    body: List[str] = []
    for line in lines[lines.index("Beschreibung") + 1 :]:
        if line in _DESCRIPTION_END:
            break
        body.append(line)
    return " ".join(body).strip() or None


def _apply_gallery(listing: Listing, html: str) -> None:
    pictures = []
    for holder, items in _GALLERY.findall(html):
        is_plan = holder.startswith("plans")
        for item in json.loads(items):
            if item.get("src"):
                pictures.append((_absolute(item["src"]), is_plan))
    if pictures:
        set_gallery(listing, pictures)


def _absolute(url: str) -> str:
    return "https:" + url if url.startswith("//") else url
