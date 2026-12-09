"""Distance and travel time to the office. Uses OpenStreetMap services, cached on disk."""

import json
import logging
import math
import os
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode

from scraper import config
from scraper.http_client import HttpClient
from scraper.models import Listing

log = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
ROUTING_URL = "https://routing.openstreetmap.de/routed-{profile}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=false"
OSM_HEADERS = {"User-Agent": "wohnung-scraper/1.0 (private apartment search)"}


class GeoService:
    def __init__(self, http: HttpClient, cache_file: str = config.GEO_CACHE_FILE):
        self._http = http
        self._cache_file = cache_file
        self._cache: Dict[str, dict] = _load_json(cache_file)

    def enrich(self, listing: Listing) -> dict:
        """Return distance/travel info for a listing, geocoding it first if needed."""
        if listing.lat is None or listing.lon is None:
            self._geocode(listing)
        if listing.lat is None or listing.lon is None:
            return {}
        distance = haversine_km(listing.lat, listing.lon, config.OFFICE_LAT, config.OFFICE_LON)
        return {
            "distance_km": round(distance, 1),
            "bike_min": self._route_minutes("bike", listing.lat, listing.lon),
            "car_min": self._route_minutes("car", listing.lat, listing.lon),
        }

    def save(self) -> None:
        os.makedirs(os.path.dirname(self._cache_file), exist_ok=True)
        with open(self._cache_file, "w", encoding="utf-8") as handle:
            json.dump(self._cache, handle, ensure_ascii=False, indent=0, sort_keys=True)

    def _geocode(self, listing: Listing) -> None:
        for query in _geocode_queries(listing):
            cache_key = f"geo:{query}"
            if cache_key not in self._cache:
                url = f"{NOMINATIM_URL}?{urlencode({'q': query, 'format': 'json', 'limit': 1, 'countrycodes': 'at'})}"
                results = self._http.get_json(url, headers=OSM_HEADERS)
                if results is None:
                    continue
                self._cache[cache_key] = (
                    {"lat": float(results[0]["lat"]), "lon": float(results[0]["lon"])} if results else {}
                )
            hit = self._cache[cache_key]
            if hit:
                listing.lat, listing.lon = hit["lat"], hit["lon"]
                listing.coords_exact = query.startswith(listing.address or "\0")
                return

    def _route_minutes(self, profile: str, lat: float, lon: float) -> Optional[int]:
        cache_key = f"route:{profile}:{lat:.4f},{lon:.4f}"
        if cache_key not in self._cache:
            url = ROUTING_URL.format(
                profile=profile, lon1=lon, lat1=lat, lon2=config.OFFICE_LON, lat2=config.OFFICE_LAT
            )
            response = self._http.get_json(url, headers=OSM_HEADERS)
            if response is None:
                return None
            routes = response.get("routes") or []
            self._cache[cache_key] = {"min": round(routes[0]["duration"] / 60)} if routes else {}
        return self._cache[cache_key].get("min")


def _geocode_queries(listing: Listing) -> Tuple[str, ...]:
    place = " ".join(part for part in (listing.zip_code, (listing.city or "").split(" ")[0]) if part)
    queries = []
    if listing.address and place:
        queries.append(f"{listing.address}, {place}")
    if listing.city and place:
        queries.append(f"{listing.city}, {listing.zip_code or ''}".strip(", "))
    if place:
        queries.append(place)
    return tuple(queries)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius_km * math.asin(math.sqrt(a))


def _load_json(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
