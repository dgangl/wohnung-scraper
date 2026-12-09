"""Builds the photo gallery of a listing: largest available variant per picture, floor plans last."""
import re
from typing import Iterable, List, Optional, Tuple

from scraper.models import Listing

MAX_IMAGES = 40
_PLAN = re.compile(r"grundriss|plan\b|floor.?plan", re.I)


def is_plan(caption: Optional[str]) -> bool:
    return bool(caption and _PLAN.search(caption))


def set_gallery(listing: Listing, pictures: Iterable[Tuple[str, bool]]) -> None:
    """Store unique pictures as {url, plan}; keep photo order, move floor plans to the end."""
    seen = set()
    photos: List[dict] = []
    plans: List[dict] = []
    for url, plan in pictures:
        if not url or url in seen:
            continue
        seen.add(url)
        (plans if plan else photos).append({"url": url, "plan": plan})
    gallery = (photos + plans)[:MAX_IMAGES]
    if not gallery:
        return
    listing.images = gallery
    listing.image = gallery[0]["url"]
