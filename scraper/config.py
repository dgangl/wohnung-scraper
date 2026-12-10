"""Search criteria and source URLs. Change values here to adjust the search."""

OFFICE_NAME = "Büro Adlerstraße 2, 4600 Wels"
OFFICE_LAT = 48.1590693
OFFICE_LON = 14.0275968

MIN_ROOMS = 2
MAX_ROOMS = 3
# Hard caps for collecting listings. The web app filters further (defaults 30–65 m², 800 €).
MAX_AREA_M2 = 80
# Below this a listing is a studio/room, not a 2-room flat.
MIN_AREA_M2 = 30
MAX_WARM_RENT = 1100

# Heating costs are often missing; this estimate per m² is used to approximate warm rent.
ESTIMATED_HEATING_PER_M2 = 1.10

WILLHABEN_SEARCHES = [
    "https://www.willhaben.at/iad/immobilien/mietwohnungen/oberoesterreich/wels",
    "https://www.willhaben.at/iad/immobilien/mietwohnungen/oberoesterreich/wels-land",
    "https://www.willhaben.at/iad/immobilien/mietwohnungen/oberoesterreich/grieskirchen",
]
IMMOSCOUT_SEARCHES = [
    "https://www.immobilienscout24.at/regional/oberoesterreich/wels/wohnung-mieten",
    "https://www.immobilienscout24.at/regional/oberoesterreich/wels-land/wohnung-mieten",
    "https://www.immobilienscout24.at/regional/oberoesterreich/grieskirchen/wohnung-mieten",
]
IMMOWELT_SEARCHES = [
    "https://www.immowelt.at/suche/mieten/wohnung/oberosterreich/stadt-wels-403/ad06at46",
    "https://www.immowelt.at/suche/mieten/wohnung/oberosterreich/wels-land-418/ad06at61",
    "https://www.immowelt.at/suche/mieten/wohnung/oberosterreich/grieskirchen-408/ad06at51",
]

WEEKEND_SEARCHES = [
    "https://www.weekend.at/de/lp-2341/wohnung-miete-wels-oberoesterreich",
    "https://www.weekend.at/de/lp-15823/wohnung-miete-wels-land-oberoesterreich",
    "https://www.weekend.at/de/lp-2332/wohnung-miete-grieskirchen-oberoesterreich",
]
IMMMO_SEARCHES = [
    "https://www.immmo.at/immo/Wohnung-mieten/Oberoesterreich/Wels-Stadt",
    "https://www.immmo.at/immo/Wohnung-mieten/Oberoesterreich/Wels-Land",
    "https://www.immmo.at/immo/Wohnung-mieten/Oberoesterreich/Grieskirchen",
]
LAWOG_SEARCHES = [
    "https://www.lawog.at/de/wohnungen/bezirk--WE/",
    "https://www.lawog.at/de/wohnungen/bezirk--WL/",
    "https://www.lawog.at/de/wohnungen/bezirk--GR/",
]
# Postcodes per district. They give every listing its district for the app's district filter,
# and dibeo.at, which searches by postcode only, gets one search per postcode.
DISTRICT_POSTCODES = {
    "Wels": ["4600"],
    "Wels-Land": [
        "4611", "4613", "4614", "4615", "4616", "4621", "4622", "4623", "4624", "4625",
        "4631", "4632", "4641", "4642", "4650", "4651", "4652", "4653", "4654", "4671", "4672",
    ],
    "Grieskirchen": [
        "4084", "4633", "4673", "4674", "4675", "4676", "4680", "4681", "4682", "4701", "4702", "4707",
        "4710", "4712", "4713", "4714", "4715", "4716", "4720", "4722", "4723", "4724", "4730",
        "4732", "4733",
    ],
}
# Places that share a postcode with a town in another district.
PLACE_DISTRICTS = {"Thalheim bei Wels": "Wels-Land"}
# Portals spell some places differently; these names are shown as one place.
PLACE_ALIASES = {
    "Edt": "Edt bei Lambach",
    "Wimsbach": "Bad Wimsbach-Neydharting",
    "Bad Wimsbach": "Bad Wimsbach-Neydharting",
    "Pichl": "Pichl bei Wels",
    "Thalheim": "Thalheim bei Wels",
}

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

# Each workflow run starts the next one, because GitHub's own scheduler skips runs for hours.
SCRAPE_INTERVAL_MINUTES = 15
SCRAPE_TIMEZONE = "Europe/Vienna"
SCRAPE_FIRST_HOUR = 6
SCRAPE_LAST_HOUR = 22
# A GitHub Actions job may run 6 hours; the night wait is split into hops shorter than that.
MAX_WAIT_SECONDS = 5 * 3600 + 30 * 60

FRESH_FLATS_FILE = ".cache/fresh-flats.json"
SYNC_STATE_FILE = "state/sync.json"
PUSH_STATE_FILE = "state/push.json"
# Same as DEFAULT_FILTERS in docs/js/filters.js; used until the app has synced its filters.
DEFAULT_NOTIFY_FILTERS = {
    "maxRent": 800,
    "maxDistanceKm": 25,
    "minAreaM2": 30,
    "maxAreaM2": 65,
    "roomOptions": ["2", "2.5", "3", "unknown"],
    "requiredFeatures": [],
    # Empty means every district and place.
    "districts": [],
    "places": [],
}
# More new flats than this in one run are announced as one summary.
MAX_SINGLE_NOTIFICATIONS = 3
GEO_CACHE_FILE = "docs/data/geo-cache.json"
# Listings unseen for this many days are dropped from the data file.
DROP_INACTIVE_AFTER_DAYS = 45
