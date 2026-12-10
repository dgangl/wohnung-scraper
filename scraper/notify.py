"""Web push for new flats. Runs after the data commit: python -m scraper.notify [--test]

The app stores each device's push subscription in state/push.json, encrypted with a public
key (RSA-OAEP + AES-GCM) because the repository is public. PUSH_DECRYPT_KEY opens it and
VAPID_PRIVATE_KEY signs the push; both are GitHub secrets.
"""

import base64
import json
import logging
import os
import sys
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import requests

from scraper import config

log = logging.getLogger("scraper.notify")

HTTP_SUBSCRIPTION_GONE = (404, 410)
PUSH_TTL_SECONDS = 6 * 3600
PAGES_WAIT_SECONDS = 300
PAGES_POLL_SECONDS = 15
SUMMARY_LINES = 3
TEST_MESSAGE = {
    "title": "Wohnungen Wels",
    "body": "Test: Benachrichtigungen kommen an.",
    "url": "./",
    "tag": "test",
}


def fresh_flats(listings: List[dict], run_at: str) -> List[dict]:
    """One listing per flat that appeared for the first time in this run on every portal."""
    groups: Dict[str, List[dict]] = defaultdict(list)
    for item in listings:
        groups[item["dedup_key"]].append(item)
    return [
        members[0]
        for members in groups.values()
        if all(item["first_seen"] == run_at for item in members) and any(item["active"] for item in members)
    ]


def save_fresh_flats(run_at: str, flats: List[dict], path: str = config.FRESH_FLATS_FILE) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"run_at": run_at, "flats": flats}, handle, ensure_ascii=False)


def load_filters(path: str = config.SYNC_STATE_FILE) -> dict:
    """The filters the app synced last, falling back to the app's defaults."""
    synced = _load_json(path, {}).get("filters", {}).get("values", {})
    return {**config.DEFAULT_NOTIFY_FILTERS, **{key: value for key, value in synced.items() if key in config.DEFAULT_NOTIFY_FILTERS}}


def matches(record: dict, filters: dict) -> bool:
    """Same rules as matchesCriteria in docs/js/filters.js."""
    rent, distance = record.get("warm_rent"), record.get("distance_km")
    if rent is not None and rent > filters["maxRent"]:
        return False
    if distance is not None and distance > filters["maxDistanceKm"]:
        return False
    area = record.get("area_m2")
    if area is not None and not filters["minAreaM2"] <= area <= filters["maxAreaM2"]:
        return False
    if _room_option(record.get("rooms")) not in filters["roomOptions"]:
        return False
    if not _in_chosen_area(record, filters):
        return False
    return all(record.get(field) is True for field in filters["requiredFeatures"])


def _in_chosen_area(record: dict, filters: dict) -> bool:
    """Chosen districts and single places add up; nothing chosen means everywhere."""
    if not filters["districts"] and not filters["places"]:
        return True
    return record.get("district") in filters["districts"] or record.get("place") in filters["places"]


def build_messages(flats: List[dict]) -> List[dict]:
    if len(flats) <= config.MAX_SINGLE_NOTIFICATIONS:
        return [_single_message(flat) for flat in flats]
    lines = [_summary_line(flat) for flat in flats[:SUMMARY_LINES]]
    if len(flats) > SUMMARY_LINES:
        lines.append(f"und {len(flats) - SUMMARY_LINES} weitere")
    return [{"title": f"{len(flats)} neue Wohnungen", "body": "\n".join(lines), "url": "./#neu", "tag": "new-flats"}]


def open_sealed(sealed: dict, private_key_pem: str) -> dict:
    """Decrypts a subscription sealed by docs/js/push.js."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    private_key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    content_key = private_key.decrypt(base64.b64decode(sealed["key"]), oaep)
    plain = AESGCM(content_key).decrypt(base64.b64decode(sealed["iv"]), base64.b64decode(sealed["data"]), None)
    return json.loads(plain)


def deliver(messages: List[dict], devices: Dict[str, dict], keys: Tuple[str, str], site_url: str) -> Tuple[List[str], int]:
    """Sends every message to every device. Returns devices that are gone and the number of failures."""
    from pywebpush import WebPushException, webpush

    vapid_key, decrypt_key = keys
    gone: List[str] = []
    failures = 0
    for device_id, device in devices.items():
        try:
            subscription = open_sealed(device["sealed"], decrypt_key)
        except (KeyError, ValueError):
            log.exception("device %s: subscription cannot be decrypted", device_id)
            failures += 1
            continue
        for message in messages:
            try:
                webpush(
                    subscription_info=subscription,
                    data=json.dumps(message, ensure_ascii=False),
                    vapid_private_key=vapid_key,
                    vapid_claims={"sub": _vapid_subject(site_url)},
                    ttl=PUSH_TTL_SECONDS,
                    headers={"Urgency": "high"},
                )
            except WebPushException as error:
                status = error.response.status_code if error.response is not None else None
                if status in HTTP_SUBSCRIPTION_GONE:
                    log.info("device %s unsubscribed (HTTP %s), removing it", device_id, status)
                    gone.append(device_id)
                    break
                log.error("device %s: push failed: %s", device_id, error)
                failures += 1
    return gone, failures


def run(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    is_test = "--test" in argv
    fresh = _load_json(config.FRESH_FLATS_FILE, {"run_at": None, "flats": []})
    filters = load_filters()
    flats = [flat for flat in fresh["flats"] if matches(flat, filters)]
    log.info("%d new flats, %d match the synced filters", len(fresh["flats"]), len(flats))
    messages = [TEST_MESSAGE] if is_test else build_messages(flats)
    if not messages:
        return 0

    keys = (os.environ.get("VAPID_PRIVATE_KEY", ""), os.environ.get("PUSH_DECRYPT_KEY", ""))
    site_url = _site_url()
    if not all(keys) or not site_url:
        log.warning("push keys or GITHUB_REPOSITORY missing, no notifications sent")
        return 0
    push_state = _load_json(config.PUSH_STATE_FILE, {"devices": {}})
    devices = push_state.get("devices", {})
    if not devices:
        log.info("no device has notifications turned on")
        return 0
    if not is_test:
        _wait_until_published(site_url, fresh["run_at"])

    gone, failures = deliver(messages, devices, keys, site_url)
    if gone:
        for device_id in gone:
            devices.pop(device_id, None)
        _save_json(config.PUSH_STATE_FILE, push_state)
    log.info("sent %d message(s) to %d device(s), %d failure(s)", len(messages), len(devices), failures)
    return 1 if failures and not devices else 0


def _wait_until_published(site_url: str, run_at: Optional[str]) -> None:
    """A tap on the notification opens the app, so wait until GitHub Pages serves the new data."""
    deadline = time.monotonic() + PAGES_WAIT_SECONDS
    data_url = f"{site_url}data/listings.json"
    while time.monotonic() < deadline:
        try:
            response = requests.get(data_url, params={"t": int(time.time())}, timeout=30)
            if response.ok and response.json().get("updated_at") == run_at:
                return
        except (requests.RequestException, ValueError) as error:
            log.warning("checking GitHub Pages failed: %s", error)
        time.sleep(PAGES_POLL_SECONDS)
    log.warning("GitHub Pages not updated after %d s, sending anyway", PAGES_WAIT_SECONDS)


def _vapid_subject(site_url: str) -> str:
    """Push services want a contact URL; py_vapid only accepts a bare https origin."""
    parts = urlsplit(site_url)
    return f"{parts.scheme}://{parts.netloc}"


def _site_url() -> Optional[str]:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repository:
        return None
    owner, name = repository.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def _single_message(flat: dict) -> dict:
    facts = [part for part in (_rooms(flat), _area(flat), flat.get("city")) if part]
    details = [_rent(flat)]
    if flat.get("distance_km") is not None:
        details.append(f"{_decimal(round(flat['distance_km'], 1))} km zum Büro")
    return {
        "title": "Neue Wohnung: " + " · ".join(facts),
        "body": " · ".join(details) + "\n" + (flat.get("title") or ""),
        "url": f"./#flat={flat['key']}",
        "tag": flat["dedup_key"],
        "image": flat.get("image"),
    }


def _summary_line(flat: dict) -> str:
    return " · ".join(part for part in (_rooms(flat), _area(flat), _rent(flat), flat.get("city")) if part)


def _rent(flat: dict) -> str:
    if flat.get("warm_rent") is None:
        return "Miete unbekannt"
    approximate = "~" if flat.get("warm_rent_estimated") else ""
    return f"{approximate}€ {round(flat['warm_rent']):,}".replace(",", ".") + " warm"


def _rooms(flat: dict) -> Optional[str]:
    return f"{_decimal(flat['rooms'])} Zi" if flat.get("rooms") is not None else None


def _area(flat: dict) -> Optional[str]:
    return f"{_decimal(round(flat['area_m2']))} m²" if flat.get("area_m2") is not None else None


def _decimal(value: float) -> str:
    return f"{value:g}".replace(".", ",") if value != int(value) else str(int(value))


def _room_option(rooms: Optional[float]) -> str:
    if rooms is None:
        return "unknown"
    return str(int(rooms)) if float(rooms).is_integer() else str(rooms)


def _load_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save_json(path: str, document: dict) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
