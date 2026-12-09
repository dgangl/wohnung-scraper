import re
from typing import Optional

from scraper import config
from scraper.models import Listing

_HEATING_INCLUDED = re.compile(
    r"inkl(\.|usive)?\s*(der\s*)?((betriebskosten|bk)\s*(und|&|\+|,)\s*)?(heiz|hk\b|warmwasser)"
    r"|heizkosten\s*(sind\s*)?(inkludiert|enthalten|inklusive)|warmmiete",
    re.I,
)


def passes_prefilter(rooms: Optional[float], area_m2: Optional[float], price: Optional[float]) -> bool:
    """Cheap filter on search-result data before detail pages are fetched. Unknown values pass."""
    if rooms is not None and not (config.MIN_ROOMS <= rooms <= config.MAX_ROOMS + 0.5):
        return False
    if area_m2 is not None and area_m2 > config.MAX_AREA_M2:
        return False
    if price is not None and price > config.MAX_WARM_RENT:
        return False
    return True


def passes_final_filter(listing: Listing) -> bool:
    if re.search(config.EXCLUDE_TITLE_PATTERN, listing.title, re.I):
        return False
    if listing.area_m2 is not None and listing.area_m2 < config.MIN_AREA_M2:
        return False
    return passes_prefilter(listing.rooms, listing.area_m2, listing.warm_rent)


_ROOMS_IN_TEXT = re.compile(r"(\d(?:[,.]5)?)\s*-?\s*(?:zimmer|zi\.|raum)", re.I)
_SINGLE_ROOM = re.compile(r"garconni[eè]re|garçonni[eè]re|single-?wohnung|1-?zi\b|einzimmer", re.I)


def infer_rooms(listing: Listing) -> None:
    """Fill a missing room count from the title or description."""
    if listing.rooms is not None:
        return
    for text in (listing.title, listing.description or ""):
        match = _ROOMS_IN_TEXT.search(text)
        if match:
            listing.rooms = float(match.group(1).replace(",", "."))
            return
        if _SINGLE_ROOM.search(text):
            listing.rooms = 1.0
            return


MAX_PLAUSIBLE_DEPOSIT_MONTHS = 6


def discard_implausible_costs(listing: Listing) -> None:
    """Advertisers sometimes mistype amounts (e.g. '2.4370,00'); hide them instead of showing nonsense."""
    if listing.deposit is None or not listing.warm_rent:
        return
    if listing.deposit > listing.warm_rent * MAX_PLAUSIBLE_DEPOSIT_MONTHS:
        listing.deposit = None
        listing.tags.append("Kaution im Inserat unplausibel")


def finalize_warm_rent(listing: Listing, text: str = "") -> None:
    """Derive warm rent from rent + heating; estimate heating from area when unknown."""
    if listing.warm_rent is not None or listing.rent_without_heating is None:
        return
    if listing.heating_cost is not None:
        listing.warm_rent = round(listing.rent_without_heating + listing.heating_cost, 2)
        return
    if text and _HEATING_INCLUDED.search(text):
        listing.warm_rent = listing.rent_without_heating
        return
    if listing.area_m2:
        listing.heating_cost = round(listing.area_m2 * config.ESTIMATED_HEATING_PER_M2, 2)
        listing.warm_rent = round(listing.rent_without_heating + listing.heating_cost, 2)
    else:
        listing.warm_rent = listing.rent_without_heating
    listing.warm_rent_estimated = True
