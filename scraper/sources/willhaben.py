import json
import logging
import re
from typing import Dict, List, Optional

from scraper import config
from scraper.http_client import HttpClient
from scraper.images import is_plan, set_gallery
from scraper.models import Listing
from scraper.sources.common import finalize_warm_rent, passes_prefilter
from scraper.text_parsing import (
    apply_commission_text,
    apply_energy_from_text,
    apply_features,
    html_to_text,
    months_to_amount,
    parse_number,
)

log = logging.getLogger(__name__)

SOURCE = "willhaben"
BASE_URL = "https://www.willhaben.at/iad/"
ROWS_PER_PAGE = 90
VAT_HEATING = 1.20

_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.WILLHABEN_SEARCHES:
        for page in range(1, config.MAX_PAGES_PER_SEARCH + 1):
            data = _next_data(http.get_html(f"{search_url}?rows={ROWS_PER_PAGE}&page={page}"))
            if not data:
                break
            result = data["props"]["pageProps"]["searchResult"]
            for advert in result["advertSummaryList"]["advertSummary"]:
                listing = _from_summary(advert)
                if listing and passes_prefilter(listing.rooms, listing.area_m2, listing.rent_without_heating):
                    listings[listing.source_id] = listing
            if page * ROWS_PER_PAGE >= int(result.get("rowsFound") or 0):
                break
    log.info("willhaben: %d candidates", len(listings))
    for listing in listings.values():
        _enrich_from_detail(http, listing)
    return list(listings.values())


def _next_data(html: Optional[str]) -> Optional[dict]:
    if not html:
        return None
    match = _NEXT_DATA.search(html)
    return json.loads(match.group(1)) if match else None


def _attributes(advert: dict) -> Dict[str, List[str]]:
    return {a["name"]: a.get("values") or [] for a in advert.get("attributes", {}).get("attribute", [])}


def _first(attributes: Dict[str, List[str]], *names: str) -> Optional[str]:
    for name in names:
        values = attributes.get(name)
        if values:
            return values[0]
    return None


def _from_summary(advert: dict) -> Optional[Listing]:
    attributes = _attributes(advert)
    seo_url = _first(attributes, "SEO_URL")
    if not seo_url:
        return None
    listing = Listing(
        source=SOURCE,
        source_id=str(advert["id"]),
        url=BASE_URL + seo_url,
        title=_first(attributes, "HEADING") or advert.get("description", ""),
        rooms=parse_number(_first(attributes, "NUMBER_OF_ROOMS")),
        area_m2=parse_number(_first(attributes, "ESTATE_SIZE/LIVING_AREA", "ESTATE_SIZE")),
        rent_without_heating=parse_number(_first(attributes, "PRICE")),
        zip_code=_first(attributes, "POSTCODE"),
        city=_first(attributes, "LOCATION"),
        image=_first(attributes, "MMO"),
        published=_first(attributes, "PUBLISHED_String"),
    )
    _apply_coordinates(listing, _first(attributes, "COORDINATES"))
    return listing


def _apply_coordinates(listing: Listing, coordinates: Optional[str], radius: Optional[str] = None) -> None:
    if not coordinates or "," not in coordinates:
        return
    lat, lon = coordinates.split(",", 1)
    listing.lat, listing.lon = float(lat), float(lon)
    listing.coords_exact = not radius or (parse_number(radius) or 0) <= 150


def _enrich_from_detail(http: HttpClient, listing: Listing) -> None:
    data = _next_data(http.get_detail_html(listing.url))
    if not data:
        finalize_warm_rent(listing)
        return
    details = data["props"]["pageProps"].get("advertDetails") or {}
    attributes = _attributes(details)
    pictures = (details.get("advertImageList") or {}).get("advertImage") or []
    set_gallery(
        listing,
        ((picture.get("referenceImageUrl") or picture.get("mainImageUrl"), is_plan(picture.get("description"))) for picture in pictures),
    )

    listing.rooms = parse_number(_first(attributes, "NO_OF_ROOMS")) or listing.rooms
    listing.area_m2 = parse_number(_first(attributes, "ESTATE_SIZE/LIVING_AREA")) or listing.area_m2
    listing.rent_without_heating = parse_number(_first(attributes, "RENTAL_PRICE/PER_MONTH")) or listing.rent_without_heating
    _apply_coordinates(listing, _first(attributes, "COORDINATES"), _first(attributes, "POSITION_RADIUS_METERS"))
    listing.address = _first(attributes, "LOCATION/ADDRESS_1")

    heating_net = parse_number(_first(attributes, "RENTAL_PRICE/HEATINGCOSTSNET"))
    total = parse_number(_first(attributes, "RENTAL_PRICE/TOTAL_ENCUMBRANCE"))
    if heating_net:
        listing.heating_cost = round(heating_net * VAT_HEATING, 2)
    elif total and listing.rent_without_heating and total > listing.rent_without_heating + 1:
        listing.heating_cost = round(total - listing.rent_without_heating, 2)

    listing.hwb = parse_number(_first(attributes, "ENERGY_HWB"))
    listing.hwb_class = _first(attributes, "ENERGY_HWB_CLASS")
    listing.fgee = parse_number(_first(attributes, "ENERGY_FGEE"))
    listing.heating_type = _first(attributes, "HEATING")
    listing.available = _first(attributes, "AVAILABLE_NOW", "AVAILABLE_DATE", "AVAILABLE_DATE_FREETEXT")

    description = html_to_text(_first(attributes, "DESCRIPTION"))
    general_texts = " ".join(
        html_to_text(values[0]) for name, values in attributes.items() if name.startswith("GENERAL_TEXT_ADVERT") and values
    )
    preferences = " ".join(attributes.get("ESTATE_PREFERENCE", []) + attributes.get("FREE_AREA/FREE_AREA_TYPE", []))
    full_text = " ".join([listing.title, description, general_texts, preferences])
    listing.description = description[:1500]

    apply_features(listing, full_text)
    apply_energy_from_text(listing, full_text)
    finalize_warm_rent(listing, full_text)

    deposit_text = _first(attributes, "ADDITIONAL_COST/DEPOSIT")
    listing.deposit = parse_number(deposit_text) if deposit_text and re.search(r"\d", deposit_text) else None
    if listing.deposit is not None and listing.deposit < 20:
        listing.deposit = months_to_amount(f"{deposit_text} Monatsmieten", listing.warm_rent)
    if listing.deposit is None:
        listing.deposit = months_to_amount(general_texts, listing.warm_rent)
    apply_commission_text(listing, _first(attributes, "ADDITIONAL_COST/FEE"))
