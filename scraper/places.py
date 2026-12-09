"""Normalised place and district per listing, for the app's district and place filters."""

import re
from typing import Dict, List, Optional

from scraper import config

# Portals add the Wels quarter ("Wels Bernardin", "Wels-Lichtenegg"); the place is still Wels.
_WELS_QUARTER = re.compile(r"^Wels[\s-]+(?!Land)\S.*$", re.I)
_LEADING_POSTCODE = re.compile(r"^\d{4}\s+")
_SAINT = re.compile(r"^Sankt\s+", re.I)

_POSTCODE_DISTRICTS: Dict[str, str] = {
    postcode: district for district, postcodes in config.DISTRICT_POSTCODES.items() for postcode in postcodes
}


def assign(records: List[dict]) -> None:
    for record in records:
        record["place"] = place_of(record.get("city"))
        record["district"] = district_of(record.get("zip_code"), record["place"])


def place_of(city: Optional[str]) -> Optional[str]:
    if not city:
        return None
    name = _LEADING_POSTCODE.sub("", " ".join(city.split()))
    if name.isupper():
        name = name.title()
    name = _SAINT.sub("St. ", name)
    if _WELS_QUARTER.match(name):
        return "Wels"
    return config.PLACE_ALIASES.get(name, name)


def district_of(zip_code: Optional[str], place: Optional[str]) -> Optional[str]:
    return config.PLACE_DISTRICTS.get(place) or _POSTCODE_DISTRICTS.get(zip_code or "")


def all_postcodes() -> List[str]:
    return list(_POSTCODE_DISTRICTS)
