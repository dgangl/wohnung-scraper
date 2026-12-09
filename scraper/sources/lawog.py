"""LAWOG (Landeswohnungsgenossenschaft OÖ): its own list of currently free flats per district.
Flats are only allocated to people registered with LAWOG, which is added as a tag."""

import logging
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from scraper import config
from scraper.http_client import HttpClient
from scraper.images import set_gallery
from scraper.models import Listing
from scraper.sources.common import finalize_warm_rent
from scraper.text_parsing import add_tag, apply_energy_from_text, apply_features, parse_number

log = logging.getLogger(__name__)

SOURCE = "lawog"
BASE_URL = "https://www.lawog.at"
LIST_IMAGE_WIDTH = "/350/"
LARGE_IMAGE_WIDTH = "/800/"
REGISTRATION_TAG = "Genossenschaft: Vergabe nur nach Vormerkung"
_HEADLINE = re.compile(r"^(.*?)\s*(\d{4})\s+(.+)$")
_NONE_VALUES = ("kein", "keine", "nein", "-")


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.LAWOG_SEARCHES:
        for listing in parse_list_page(http.get_html(search_url)):
            listings[listing.source_id] = listing
    log.info("lawog: %d candidates", len(listings))
    for listing in listings.values():
        html = http.get_detail_html(listing.url)
        if html:
            apply_detail_page(listing, html)
    return list(listings.values())


def parse_list_page(html: Optional[str]) -> List[Listing]:
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    return [listing for listing in (_from_box(box) for box in soup.select(".kasten.ce-object")) if listing]


def _from_box(box) -> Optional[Listing]:
    object_id = box.get("data-id")
    headline = box.select_one(".headline")
    if not object_id or not headline:
        return None
    match = _HEADLINE.match(headline.get_text(" ", strip=True))
    street, zip_code, city = (match.group(1), match.group(2), match.group(3)) if match else (None, None, None)
    listing = Listing(
        source=SOURCE,
        source_id=object_id,
        url=f"{BASE_URL}/de/wohnungen/immobilie--{object_id}/",
        title=f"LAWOG-Wohnung {street or ''}, {city or ''}".strip(" ,"),
        address=f"{street}, {zip_code} {city}" if match else None,
        zip_code=zip_code,
        city=city,
    )
    image = box.select_one("img")
    if image and image.get("src"):
        large = BASE_URL + image["src"].replace(LIST_IMAGE_WIDTH, LARGE_IMAGE_WIDTH)
        set_gallery(listing, [(large, False)])
    add_tag(listing, REGISTRATION_TAG)
    return listing


def apply_detail_page(listing: Listing, html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    facts = {}
    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            facts[cells[0].get_text(" ", strip=True).rstrip(":")] = cells[1].get_text(" ", strip=True)

    listing.area_m2 = parse_number(facts.get("Fläche"))
    listing.rooms = parse_number(facts.get("Räume"))
    listing.rent_without_heating = parse_number(facts.get("Miete"))
    listing.deposit = parse_number(facts.get("einmalige Kaution"))
    listing.commission = 0.0
    listing.hwb = parse_number(facts.get("HWBsk") or facts.get("HWB"))
    listing.fgee = parse_number(facts.get("fGEEE") or facts.get("fGEE"))
    listing.heating_type = facts.get("Heizung") or None
    listing.has_parking = _yes_no(facts.get("KFZ-Platz"))
    listing.has_outdoor = _yes_no(facts.get("Freifläche"))
    if listing.rooms:
        listing.title = f"{listing.rooms:g}-Raum-{listing.title}"

    text = " ".join(f"{label} {value}" for label, value in facts.items())
    apply_features(listing, text)
    apply_energy_from_text(listing, text)
    finalize_warm_rent(listing, text)


def _yes_no(value: Optional[str]) -> Optional[bool]:
    if not value:
        return None
    return not value.strip().lower().startswith(_NONE_VALUES)
