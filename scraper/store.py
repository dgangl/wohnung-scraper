"""Merges each run into docs/data/listings.json, keeping first_seen/last_seen history."""

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Set

from scraper import config


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load(path: str = config.DATA_FILE) -> dict:
    if not os.path.exists(path):
        return {"listings": []}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def merge(previous: dict, scraped: Iterable[dict], healthy_sources: Set[str], run_at: str) -> List[dict]:
    """Combine old and new listings.

    A listing missing from this run is only marked inactive when its source ran fine,
    so a blocked or broken source doesn't wipe out its listings.
    """
    old_by_key: Dict[str, dict] = {item["key"]: item for item in previous.get("listings", [])}
    merged: Dict[str, dict] = {}
    for item in scraped:
        old = old_by_key.get(item["key"], {})
        item["first_seen"] = old.get("first_seen", run_at)
        item["last_seen"] = run_at
        item["active"] = True
        item["price_history"] = _price_history(old, item)
        merged[item["key"]] = item

    cutoff = datetime.fromisoformat(run_at) - timedelta(days=config.DROP_INACTIVE_AFTER_DAYS)
    for key, old in old_by_key.items():
        if key in merged:
            continue
        if old["source"] in healthy_sources:
            old["active"] = False
        if datetime.fromisoformat(old["last_seen"]) >= cutoff:
            merged[key] = old
    return sorted(merged.values(), key=lambda item: item["first_seen"], reverse=True)


def save(document: dict, path: str = config.DATA_FILE) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=1)
    os.replace(temporary, path)


def _price_history(old: dict, item: dict) -> List[dict]:
    history = list(old.get("price_history") or [])
    price = item.get("warm_rent")
    if price is not None and (not history or history[-1]["warm_rent"] != price):
        history.append({"at": item["last_seen"], "warm_rent": price})
    return history[-10:]
