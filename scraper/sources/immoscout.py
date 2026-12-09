import html as html_lib
import json
import logging
import re
from typing import Dict, Iterator, List, Optional, Tuple

from bs4 import BeautifulSoup

from scraper import config
from scraper.http_client import HttpClient
from scraper.images import is_plan, set_gallery
from scraper.models import Listing
from scraper.sources.common import finalize_warm_rent, passes_prefilter
from scraper.text_parsing import (
    apply_commission_text,
    apply_energy_from_text,
    apply_features,
    months_to_amount,
    page_lines,
    parse_number,
    value_after,
)

log = logging.getLogger(__name__)

SOURCE = "immoscout24"
_STATE = re.compile(r"window\.__INITIAL_STATE__=(.*?)</script>", re.S)
_JS_UNDEFINED = re.compile(r"(?<=[:\[,])undefined(?=[,\]}])")
_PICTURE_URL = re.compile(r"https://pictures\.immobilienscout24\.de/\S*?legacy_thumbnail/(\d+)x[\d.]+/format/\w+/\S+/([\w.-]+)")
_PICTURE_SERVER_URL = re.compile(r"https://pictures\.immobilienscout24\.de/\S*?/pictureserver/loadPicture\?\S*?id=([\w.-]+)")
_PICTURE_SERVER_QUALITY = 90
_ORIGINAL_WIDTH = 10_000


def scrape(http: HttpClient) -> List[Listing]:
    listings: Dict[str, Listing] = {}
    for search_url in config.IMMOSCOUT_SEARCHES:
        for page in range(1, config.MAX_PAGES_PER_SEARCH + 1):
            url = search_url if page == 1 else f"{search_url}/seite-{page}"
            state = _initial_state(http.get_html(url))
            results = (((state or {}).get("reduxAsyncConnect") or {}).get("pageData") or {}).get("results") or {}
            hits = results.get("hits") or []
            for hit in hits:
                listing = _from_hit(hit)
                if listing and passes_prefilter(listing.rooms, listing.area_m2, listing.warm_rent):
                    listings[listing.source_id] = listing
            total_pages = (results.get("pagination") or {}).get("totalPages") or 1
            if not hits or page >= total_pages:
                break
    log.info("immoscout24: %d candidates", len(listings))
    for listing in listings.values():
        _enrich_from_detail(http, listing)
    return list(listings.values())


def _initial_state(html: Optional[str]) -> Optional[dict]:
    if not html:
        return None
    match = _STATE.search(html)
    if not match:
        return None
    state, _ = json.JSONDecoder().raw_decode(_JS_UNDEFINED.sub("null", match.group(1)))
    return state


def _from_hit(hit: dict) -> Optional[Listing]:
    if (hit.get("meta") or {}).get("transferType") not in (None, "RENT"):
        return None
    location = hit.get("location") or {}
    address = hit.get("addressString") or ""
    zip_match = re.match(r"(\d{4})\s+(.*)", address.split(",")[-1].strip())
    listing = Listing(
        source=SOURCE,
        source_id=hit["exposeId"],
        url=(hit.get("links") or {}).get("absoluteURL") or f"https://www.immobilienscout24.at/expose/{hit['exposeId']}",
        title=html_lib.unescape(hit.get("headline") or ""),
        rooms=parse_number(hit.get("numberOfRooms")),
        area_m2=parse_number(hit.get("primaryArea")),
        # primaryPrice is the total incl. heating where the advertiser provides heating costs.
        warm_rent=parse_number(hit.get("primaryPrice")) or None,  # 0 means "on request" (projects)
        address=address if "," in address else None,
        zip_code=zip_match.group(1) if zip_match else None,
        city=zip_match.group(2) if zip_match else None,
        lat=location.get("lat"),
        lon=location.get("lon"),
        coords_exact=(location.get("radius") or 0) <= 150,
        image=(hit.get("primaryPictureImageProps") or {}).get("src"),
        published=hit.get("dateCreated"),
    )
    return listing


def _enrich_from_detail(http: HttpClient, listing: Listing) -> None:
    html = http.get_detail_html(listing.url)
    if not html:
        listing.rent_without_heating = listing.warm_rent
        listing.warm_rent = None
        finalize_warm_rent(listing)
        return
    lines = page_lines(html)
    text = " ".join(lines)
    set_gallery(listing, _gallery(html))

    list_price = listing.warm_rent
    total_rent = parse_number(value_after(lines, "Gesamtmiete"))
    heating_net = parse_number(value_after(lines, "Heizkosten Netto"))
    heating_vat = parse_number(value_after(lines, "USt. Heizkosten")) or 0.0
    if heating_net:
        listing.heating_cost = round(heating_net + heating_vat, 2)
    listing.warm_rent = None
    if total_rent:
        listing.rent_without_heating = total_rent
    elif list_price and listing.heating_cost:
        listing.rent_without_heating = round(list_price - listing.heating_cost, 2)
    else:
        listing.rent_without_heating = list_price
    finalize_warm_rent(listing, text)

    listing.heating_type = _heating_type(lines)
    hwb_line = value_after(lines, "Heizwärmebedarf (HWB)")
    listing.hwb = parse_number(hwb_line)
    if hwb_line:
        index = lines.index(hwb_line)
        candidate = lines[index + 1].strip() if index + 1 < len(lines) else ""
        listing.hwb_class = candidate if re.fullmatch(r"[A-G]\+{0,3}", candidate) else None
    listing.fgee = parse_number(value_after(lines, "Gesamtenergieeffizienzfaktor (fGEE)"))

    deposit_line = next((line for line in lines if line.startswith("Kaution")), None)
    deposit_value = deposit_line.split(":", 1)[1] if deposit_line and ":" in deposit_line else value_after(lines, "Kaution")
    listing.deposit = months_to_amount(deposit_value, listing.warm_rent) or parse_number(deposit_value)
    commission_line = next((line for line in lines if line.startswith("Provision")), None)
    apply_commission_text(listing, commission_line)

    description_start = next((i for i, line in enumerate(lines) if line.startswith("Gesamtenergieeffizienzfaktor")), None)
    if description_start is not None:
        listing.description = " ".join(lines[description_start + 3 : description_start + 25])[:1500]
    apply_features(listing, text)
    apply_energy_from_text(listing, text)


def _heating_type(lines: List[str]) -> Optional[str]:
    try:
        start = lines.index("Heizung")
    except ValueError:
        return None
    parts = []
    for line in lines[start + 1 : start + 8]:
        if line.startswith("Heizwärmebedarf") or line.startswith("Gesamtenergie"):
            break
        if line not in (",",):
            parts.append(line)
    return ", ".join(parts) or None


def _gallery(html: str) -> Iterator[Tuple[str, bool]]:
    """Yield the best rendition of every gallery picture, flagged as floor plan by its alt text."""
    gallery = BeautifulSoup(html, "html.parser").select_one('[data-testid="photogallery"]')
    if not gallery:
        return
    best: Dict[str, Tuple[int, str]] = {}
    captions: Dict[str, str] = {}
    order: List[str] = []
    for element in gallery.find_all(["img", "source"]):
        candidates = " ".join(filter(None, [element.get("src"), element.get("srcset")]))
        for picture_id, width, url in _picture_candidates(candidates):
            if picture_id not in best:
                order.append(picture_id)
            if width > best.get(picture_id, (0, ""))[0]:
                best[picture_id] = (width, url)
            if element.name == "img" and element.get("alt"):
                captions.setdefault(picture_id, element["alt"])
    for picture_id in order:
        yield best[picture_id][1], is_plan(captions.get(picture_id))


def _picture_candidates(text: str) -> Iterator[Tuple[str, int, str]]:
    """Yield (picture id, width, url); picture-server links deliver the original size."""
    for match in _PICTURE_URL.finditer(text):
        yield match.group(2), int(match.group(1)), match.group(0)
    for match in _PICTURE_SERVER_URL.finditer(text):
        url = re.sub(r"q=\d+", f"q={_PICTURE_SERVER_QUALITY}", match.group(0))
        yield match.group(1), _ORIGINAL_WIDTH, url
