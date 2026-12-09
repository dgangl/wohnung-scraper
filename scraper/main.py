"""Entry point: python -m scraper.main"""

import logging
import re
import sys
from typing import Callable, Dict, List

from scraper import config, store
from scraper.geo import GeoService
from scraper.http_client import HttpClient
from scraper.models import Listing
from scraper.sources import dibeo, immmo, immoscout, immowelt, lawog, weekend, willhaben
from scraper.sources.common import discard_implausible_costs, infer_rooms, passes_final_filter

log = logging.getLogger("scraper")

SOURCES: Dict[str, Callable[[HttpClient], List[Listing]]] = {
    willhaben.SOURCE: willhaben.scrape,
    immoscout.SOURCE: immoscout.scrape,
    immowelt.SOURCE: immowelt.scrape,
    weekend.SOURCE: weekend.scrape,
    dibeo.SOURCE: dibeo.scrape,
    lawog.SOURCE: lawog.scrape,
    immmo.SOURCE: immmo.scrape,
}


def run() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    http = HttpClient()
    geo = GeoService(http)
    run_at = store.now_iso()

    scraped: List[dict] = []
    source_status: Dict[str, dict] = {}
    for name, scrape in SOURCES.items():
        try:
            listings = scrape(http)
        except Exception:  # one broken site must not stop the others
            log.exception("source %s failed", name)
            source_status[name] = {"ok": False, "count": 0}
            continue
        for listing in listings:
            infer_rooms(listing)
            discard_implausible_costs(listing)
        matching = [listing for listing in listings if passes_final_filter(listing)]
        source_status[name] = {"ok": len(listings) > 0, "count": len(matching)}
        log.info("%s: %d listings match the criteria", name, len(matching))
        scraped.extend(_to_record(listing, geo) for listing in matching)

    geo.save()
    previous = store.load()
    healthy = {name for name, status in source_status.items() if status["ok"]}
    document = {
        "updated_at": run_at,
        "office": {"name": config.OFFICE_NAME, "lat": config.OFFICE_LAT, "lon": config.OFFICE_LON},
        "criteria": {
            "rooms": [config.MIN_ROOMS, config.MAX_ROOMS],
            "max_area_m2": config.MAX_AREA_M2,
            "max_warm_rent": config.MAX_WARM_RENT,
        },
        "sources": source_status,
        "listings": store.merge(previous, scraped, healthy, run_at),
    }
    store.save(document)
    active = sum(1 for item in document["listings"] if item["active"])
    log.info("saved %d listings (%d active)", len(document["listings"]), active)
    return 0 if healthy else 1


def _to_record(listing: Listing, geo: GeoService) -> dict:
    record = listing.to_dict()
    record.update(geo.enrich(listing))
    record.update(listing.to_dict())  # geocoding may have filled lat/lon
    record["key"] = listing.key
    record["price_per_m2"] = (
        round(listing.warm_rent / listing.area_m2, 2) if listing.warm_rent and listing.area_m2 else None
    )
    known_costs = [cost for cost in (listing.deposit, listing.commission) if cost is not None]
    record["upfront_cost"] = round(sum(known_costs), 2) if known_costs else None
    record["dedup_key"] = _dedup_key(listing)
    return record


def _dedup_key(listing: Listing) -> str:
    """Same flat on several portals: same postcode, size and the first title words."""
    area = round(listing.area_m2) if listing.area_m2 else "?"
    words = re.findall(r"[a-zäöüß0-9]{3,}", listing.title.lower())[:3]
    return f"{listing.zip_code or '?'}|{area}|{' '.join(words)}"


if __name__ == "__main__":
    sys.exit(run())
