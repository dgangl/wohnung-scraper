"""Groups listings of the same flat across portals by giving them one dedup_key.

Portals word their titles differently, so listings are compared by facts instead:
same postcode, the same living area (up to rounding), no conflicting street, and either
the same rent to the euro or the same street address with house number.
"""

import re
from typing import Dict, List, Optional, Tuple

# Portals copy figures verbatim; only rounding (57.65 -> 58 m²) differs.
AREA_TOLERANCE_M2 = 0.5
# With both warm and cold rent agreeing, rounding of a few cents to a euro is fine; a single
# matching rent is weak evidence among many similar flats, so it must match to the cent.
RENT_TOLERANCE_EUR = 1.0
SINGLE_RENT_TOLERANCE_EUR = 0.05
TITLE_WORDS = 3

_STREET_SUFFIXES = ((r"straße\b|strasse\b|str\.", "str"), (r"gasse\b", "g"), (r"platz\b", "pl"))


def title_key(record: dict) -> str:
    """Fallback key from postcode, rounded area and the first title words."""
    area = round(record["area_m2"]) if record.get("area_m2") else "?"
    words = re.findall(r"[a-zäöüß0-9]{3,}", (record.get("title") or "").lower())[:TITLE_WORDS]
    return f"{record.get('zip_code') or '?'}|{area}|{' '.join(words)}"


def assign_groups(records: List[dict]) -> None:
    """Sets the same dedup_key on all records that describe one flat."""
    parent = list(range(len(records)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for first in range(len(records)):
        for second in range(first + 1, len(records)):
            if same_flat(records[first], records[second]):
                parent[root(second)] = root(first)

    group_keys: Dict[int, str] = {}
    for index, record in enumerate(records):
        current = record.get("dedup_key") or title_key(record)
        group = root(index)
        group_keys[group] = min(group_keys.get(group, current), current)
    for index, record in enumerate(records):
        record["dedup_key"] = group_keys[root(index)]


def same_flat(first: dict, second: dict) -> bool:
    if first.get("dedup_key") and first.get("dedup_key") == second.get("dedup_key"):
        return True
    if first["source"] == second["source"]:
        return False
    if not first.get("zip_code") or first.get("zip_code") != second.get("zip_code"):
        return False
    if not _close(first.get("area_m2"), second.get("area_m2"), AREA_TOLERANCE_M2):
        return False
    first_street, second_street = _street(first.get("address")), _street(second.get("address"))
    if first_street and second_street and first_street[0] != second_street[0]:
        return False
    same_house = bool(first_street and second_street and first_street[1] and first_street == second_street)
    return same_house or _same_rent(first, second)


def _same_rent(first: dict, second: dict) -> bool:
    """Every rent known on both sides agrees (see the tolerances above)."""
    pairs = [
        (first[field], second[field])
        for field in ("warm_rent", "rent_without_heating")
        if not first.get(f"{field}_estimated") and not second.get(f"{field}_estimated")
        and first.get(field) is not None and second.get(field) is not None
    ]
    tolerance = RENT_TOLERANCE_EUR if len(pairs) > 1 else SINGLE_RENT_TOLERANCE_EUR
    return bool(pairs) and all(_close(one, other, tolerance) for one, other in pairs)


def _close(first: Optional[float], second: Optional[float], tolerance: float) -> bool:
    return first is not None and second is not None and abs(first - second) <= tolerance


def _street(address: Optional[str]) -> Optional[Tuple[str, str]]:
    """'Innbachtalstraße 43/8, 4632 Pichl' -> ('innbachtalstr', '43'); house number may be ''."""
    if not address:
        return None
    street = address.split(",")[0].lower()
    if re.match(r"\s*\d{4}\b", street):
        return None
    for pattern, replacement in _STREET_SUFFIXES:
        street = re.sub(pattern, replacement, street)
    match = re.match(r"([^\d]*)(\d*)", street)
    name = re.sub(r"[^a-zäöüß]", "", match.group(1))
    if name.endswith("nr"):
        name = name[: -len("nr")]
    return (name, match.group(2)) if name else None
