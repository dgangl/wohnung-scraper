"""Search criteria and source URLs. Change values here to adjust the search."""

OFFICE_NAME = "Büro Adlerstraße 2, 4600 Wels"
OFFICE_LAT = 48.1590693
OFFICE_LON = 14.0275968

MIN_ROOMS = 2
MAX_ROOMS = 3
MAX_AREA_M2 = 65
# Below this a listing is a studio/room, not a 2-room flat.
MIN_AREA_M2 = 30
# Hard cap for collecting listings. The web UI filters further (default 800 €).
MAX_WARM_RENT = 900

# Heating costs are often missing; this estimate per m² is used to approximate warm rent.
ESTIMATED_HEATING_PER_M2 = 1.10

WILLHABEN_SEARCHES = [
    "https://www.willhaben.at/iad/immobilien/mietwohnungen/oberoesterreich/wels",
    "https://www.willhaben.at/iad/immobilien/mietwohnungen/oberoesterreich/wels-land",
]
IMMOSCOUT_SEARCHES = [
    "https://www.immobilienscout24.at/regional/oberoesterreich/wels/wohnung-mieten",
    "https://www.immobilienscout24.at/regional/oberoesterreich/wels-land/wohnung-mieten",
]
IMMOWELT_SEARCHES = [
    "https://www.immowelt.at/suche/mieten/wohnung/oberosterreich/stadt-wels-403/ad06at46",
    "https://www.immowelt.at/suche/mieten/wohnung/oberosterreich/wels-land-418/ad06at61",
]

# Listings whose title matches this are rooms or short stays, not flats.
EXCLUDE_TITLE_PATTERN = r"monteur|wg-zimmer|studentenzimmer|einzelzimmer|doppelzimmer|kurzzeitmiete|ferienwohnung|zimmer zu vermieten"

MAX_PAGES_PER_SEARCH = 10
REQUEST_DELAY_SECONDS = 1.0

DATA_FILE = "docs/data/listings.json"
GEO_CACHE_FILE = "docs/data/geo-cache.json"
# Listings unseen for this many days are dropped from the data file.
DROP_INACTIVE_AFTER_DAYS = 45
