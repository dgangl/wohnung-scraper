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

WEEKEND_SEARCHES = [
    "https://www.weekend.at/de/lp-2341/wohnung-miete-wels-oberoesterreich",
    "https://www.weekend.at/de/lp-15823/wohnung-miete-wels-land-oberoesterreich",
]
IMMMO_SEARCHES = [
    "https://www.immmo.at/immo/Wohnung-mieten/Oberoesterreich/Wels-Stadt",
    "https://www.immmo.at/immo/Wohnung-mieten/Oberoesterreich/Wels-Land",
]
LAWOG_SEARCHES = [
    "https://www.lawog.at/de/wohnungen/bezirk--WE/",
    "https://www.lawog.at/de/wohnungen/bezirk--WL/",
]
# Postcodes of Wels and Wels-Land; dibeo.at searches by postcode only.
WELS_POSTCODES = [
    "4600", "4611", "4613", "4614", "4615", "4616", "4621", "4622", "4623", "4624", "4625",
    "4631", "4632", "4641", "4642", "4650", "4651", "4652", "4653", "4654", "4671", "4672",
]

# Listings whose title matches this are rooms or short stays, not flats.
EXCLUDE_TITLE_PATTERN = r"monteur|wg-zimmer|studentenzimmer|einzelzimmer|doppelzimmer|kurzzeitmiete|ferienwohnung|zimmer zu vermieten"

MAX_PAGES_PER_SEARCH = 10
REQUEST_DELAY_SECONDS = 1.0

DATA_FILE = "docs/data/listings.json"
# The scrape runs every 15 minutes. Detail pages are reused for this long, so a run mostly
# reads search pages and only opens listings it has not seen recently.
PAGE_CACHE_DIR = ".cache/pages"
DETAIL_PAGE_MAX_AGE_HOURS = 6
# Without real changes (new, gone, price) the data file is rewritten only this often,
# which keeps the commit history small.
REFRESH_DATA_AFTER_HOURS = 2

FRESH_FLATS_FILE = ".cache/fresh-flats.json"
SYNC_STATE_FILE = "state/sync.json"
PUSH_STATE_FILE = "state/push.json"
# Same as DEFAULT_FILTERS in docs/js/filters.js; used until the app has synced its filters.
DEFAULT_NOTIFY_FILTERS = {
    "maxRent": 800,
    "maxDistanceKm": 25,
    "roomOptions": ["2", "2.5", "3", "unknown"],
    "requiredFeatures": [],
}
# More new flats than this in one run are announced as one summary.
MAX_SINGLE_NOTIFICATIONS = 3
GEO_CACHE_FILE = "docs/data/geo-cache.json"
# Listings unseen for this many days are dropped from the data file.
DROP_INACTIVE_AFTER_DAYS = 45
