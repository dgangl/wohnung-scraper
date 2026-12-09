from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class Listing:
    source: str
    source_id: str
    url: str
    title: str
    rooms: Optional[float] = None
    area_m2: Optional[float] = None

    # Rent excluding heating (incl. Betriebskosten + USt) and heating costs (gross).
    rent_without_heating: Optional[float] = None
    heating_cost: Optional[float] = None
    # Warm rent incl. heating; warm_rent_estimated is True when heating was approximated.
    warm_rent: Optional[float] = None
    warm_rent_estimated: bool = False

    deposit: Optional[float] = None
    commission: Optional[float] = None
    commission_text: Optional[str] = None

    heating_type: Optional[str] = None
    hwb: Optional[float] = None
    hwb_class: Optional[str] = None
    fgee: Optional[float] = None

    has_kitchen: Optional[bool] = None
    has_storage: Optional[bool] = None
    has_parking: Optional[bool] = None
    has_ev_charging: Optional[bool] = None
    has_outdoor: Optional[bool] = None

    address: Optional[str] = None
    zip_code: Optional[str] = None
    city: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    coords_exact: bool = False

    image: Optional[str] = None
    images: List[dict] = field(default_factory=list)
    published: Optional[str] = None
    available: Optional[str] = None
    description: Optional[str] = None
    tags: List[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_id}"

    def to_dict(self) -> dict:
        return {name: _clean(value) for name, value in asdict(self).items()}


def _clean(value):
    """Drop invalid unicode (lone surrogates) that some portals embed in their text."""
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    return value
