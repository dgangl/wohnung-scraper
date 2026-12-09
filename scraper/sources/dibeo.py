"""dibeo.at: agency and developer listings (also what bazar.at links to). Search pages are
per postcode; both search and detail pages embed their data as JSON in <script id="ng-state">."""

import html as html_entities
import json
import logging
import re
from typing import Dict, Iterator, List, Optional

from scraper import config, places
from scraper.http_client import HttpClient
from scraper.images import is_plan, set_gallery
from scraper.models import Listing
from scraper.sources.common import finalize_warm_rent, passes_prefilter
from scraper.text_parsing import (
    apply_commission_text,
    apply_energy_from_text,
    apply_features,
    html_to_text,
    parse_number,
)

log = logging.getLogger(__name__)

SOURCE = "dibeo"
BASE_URL = "https://www.dibeo.at"
SEARCH_URL = BASE_URL + "/obj/w-wohnung-miete/ooe/{postcode}/cvbl"
IMAGE_VARIANT = "big-webp"
_NG_STATE = re.compile(r'<script id="ng-state" type="application/json">(.*?)</script>', re.S)
_EQUIPMENT_FEATURES = {"cellar": "has_storage", "parking": "has_parking"}


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for postcode in places.all_postcodes():
        search_url = SEARCH_URL.format(postcode=postcode)
        for page in range(config.MAX_PAGES_PER_SEARCH):
            items = list(search_items(http.get_html(search_url if page == 0 else f"{search_url}?page={page}")))
            for item in items:
                listing = from_search_item(item)
                if listing and passes_prefilter(listing.rooms, listing.area_m2, listing.rent_without_heating):
                    listings[listing.source_id] = listing
            if not items or not _has_next_page(items):
                break
    log.info("dibeo: %d candidates", len(listings))
    for listing in listings.values():
        real_estate = detail_real_estate(http.get_detail_html(listing.url))
        if real_estate:
            apply_detail(listing, real_estate)
    return list(listings.values())


def _ng_state(html: Optional[str]) -> Optional[dict]:
    match = _NG_STATE.search(html or "")
    return json.loads(match.group(1)) if match else None


def _walk(node) -> Iterator[dict]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def search_items(html: Optional[str]) -> Iterator[dict]:
    state = _ng_state(html)
    for node in _walk(state):
        if "minPrice" in node and "projectId" in node:
            yield node


def _has_next_page(items: List[dict]) -> bool:
    # The page object is not attached to the items; a full page means there may be more.
    return len(items) >= 25


def _is_in_search_area(location: dict) -> bool:
    district = (location.get("district") or "").lower()
    return any(name.split("-")[0].lower() in district for name in config.DISTRICT_POSTCODES)


def from_search_item(item: dict) -> Optional[Listing]:
    location = item.get("location") or {}
    if item.get("legalForm") != "MIETE" or not _is_in_search_area(location):
        return None
    listing = Listing(
        source=SOURCE,
        source_id=str(item["id"]),
        url=f"{BASE_URL}/expose/{item['id']}",
        title=html_entities.unescape(item.get("title") or ""),
        rooms=parse_number(item.get("minRoomsCount")),
        area_m2=parse_number(item.get("minArea")),
        rent_without_heating=parse_number(item.get("minPrice")),
        zip_code=location.get("zip"),
        city=location.get("municipality"),
        description=html_to_text(item.get("description")) or None,
    )
    _apply_images(listing, item.get("images") or [])
    return listing


def detail_real_estate(html: Optional[str]) -> Optional[dict]:
    for node in _walk(_ng_state(html)):
        if isinstance(node.get("realEstate"), dict):
            return node["realEstate"]
    return None


def apply_detail(listing: Listing, real_estate: dict) -> None:
    price = real_estate.get("price") or {}
    prices = price.get("filteredPrices") or {}
    gross_rent = parse_number(prices.get("totalGrossRent"))
    gross_total = parse_number(prices.get("totalGrossCharge"))
    if gross_rent:
        listing.rent_without_heating = gross_rent
        if gross_total and gross_total > gross_rent:
            listing.heating_cost = round(gross_total - gross_rent, 2)
    listing.deposit = parse_number((price.get("deposit") or {}).get("price"))
    apply_commission_text(listing, price.get("commission"))

    energy = real_estate.get("legalHeating") or {}
    listing.hwb = parse_number(energy.get("hwb"))
    listing.hwb_class = energy.get("hwbClass")
    listing.fgee = parse_number(energy.get("fgee"))

    areas = real_estate.get("areas") or {}
    listing.area_m2 = parse_number(areas.get("livingSpace")) or listing.area_m2
    listing.rooms = parse_number(real_estate.get("roomsCount")) or listing.rooms

    location = real_estate.get("location") or {}
    street = location.get("street")
    if street:
        listing.address = f"{street}, {location.get('zip') or ''} {location.get('municipality') or ''}".strip()
    if street and location.get("latitude") and location.get("longitude") and not location.get("lessAccurate"):
        listing.lat, listing.lon = location["latitude"], location["longitude"]
        listing.coords_exact = True

    equipment = real_estate.get("equipment") or {}
    for flag, attribute in _EQUIPMENT_FEATURES.items():
        if equipment.get(flag) is True:
            setattr(listing, attribute, True)

    listing.title = html_entities.unescape(real_estate.get("title") or "") or listing.title
    listing.description = html_to_text(real_estate.get("description")) or listing.description
    text = listing.description or ""
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    finalize_warm_rent(listing, text)
    _apply_images(listing, real_estate.get("images") or [])


def _apply_images(listing: Listing, images: List[dict]) -> None:
    pictures = []
    for image in images:
        if image.get("domain") and image.get("path") and image.get("title"):
            url = f"{image['domain']}/{image['path']}/{IMAGE_VARIANT}/{image['title']}.webp"
            pictures.append((url, is_plan(image["title"])))
    if pictures:
        set_gallery(listing, pictures)
