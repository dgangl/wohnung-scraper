"""Entry point: python -m scraper.main"""

import copy
import logging
import sys
from typing import Callable, Dict, List

from scraper import config, dedup, notify, places, store
from scraper.geo import GeoService
from scraper.http_client import HttpClient, PageCache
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
    http = HttpClient(page_cache=PageCache(config.PAGE_CACHE_DIR, config.DETAIL_PAGE_MAX_AGE_HOURS * 3600))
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
    # merge() and assign_groups() update the old records in place; keep the stored state for comparison.
    stored = copy.deepcopy(previous)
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
    places.assign(document["listings"])
    dedup.assign_groups(document["listings"])
    fresh = notify.fresh_flats(document["listings"], run_at)
    notify.save_fresh_flats(run_at, fresh)
    active = sum(1 for item in document["listings"] if item["active"])
    if store.has_real_changes(stored, document) or store.is_older_than(stored, run_at, config.REFRESH_DATA_AFTER_HOURS):
        store.save(document)
        log.info("saved %d listings (%d active, %d new flats)", len(document["listings"]), active, len(fresh))
    else:
        log.info("no changes in %d listings, data file kept", len(document["listings"]))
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
    record["dedup_key"] = dedup.title_key(record)
    return record


if __name__ == "__main__":
    sys.exit(run())
