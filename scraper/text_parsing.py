"""Helpers to turn free text from listings into numbers and feature flags."""

import re
from typing import List, Optional

from bs4 import BeautifulSoup

from scraper.models import Listing

_NUMBER = re.compile(r"-?\d[\d.,]*")
_THOUSANDS_ONLY = re.compile(r"^\d{1,3}(\.\d{3})+$")


def parse_number(text) -> Optional[float]:
    """Parse Austrian/German formatted numbers: '1.146,72', '49,1', '72.5', '€ 629,22'."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    match = _NUMBER.search(str(text).replace("\xa0", " "))
    if not match:
        return None
    raw = match.group(0).rstrip(".,")
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        raw = raw.replace(",", ".")
    elif _THOUSANDS_ONLY.match(raw):
        raw = raw.replace(".", "")
    try:
        return float(raw)
    except ValueError:
        return None


def html_to_text(html: Optional[str]) -> str:
    if not html:
        return ""
    return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)


def page_lines(html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text("\n", strip=True).split("\n")


def value_after(lines: List[str], label: str, max_lookahead: int = 3) -> Optional[str]:
    """Return the first non-trivial line following an exact label line."""
    for index, line in enumerate(lines):
        if line.strip().lower() == label.lower():
            for candidate in lines[index + 1 : index + 1 + max_lookahead]:
                if candidate.strip() not in ("", "€", ",", ":"):
                    return candidate.strip()
    return None


_FEATURES = {
    "has_kitchen": (
        r"einbauk[üu]che|k[üu]chenzeile|k[üu]chenblock|k[üu]chenabl[öo]se|"
        r"(ausgestattete|eingerichtete|(?<!un)m[öo]blierte|komplette|neue) (einbau|wohn)?k[üu]che|"
        r"k[üu]che (ist |wird )?(vorhanden|inkl|inklusive|m[öo]bliert|eingerichtet|ausgestattet|[üu]bernommen)|"
        r"k[üu]che mit (allen |s[äa]mtlichen )?(e-?|elektro)?(ger[äa]ten|geschirrsp|k[üu]hlschrank|herd|ceran|backrohr|induktion)|"
        r"inkl(\.|usive)? (der |einer )?(einbau)?k[üu]che|teilm[öo]bliert|vollm[öo]bliert|(?<!un)m[öo]blierte wohnung",
        r"(ohne|keine) (einbau)?k[üu]che|k[üu]che (ist |muss )?(nicht vorhanden|selbst|vom mieter|vom nachmieter)",
    ),
    "has_storage": (
        r"abstellraum|abstellkammer|abstellr[äa]ume|kellerabteil|kellerraum|keller\b|speis\b|schrankraum|lagerraum",
        r"(ohne|kein) (abstellraum|keller)",
    ),
    "has_parking": (
        r"parkplatz|stellplatz|tiefgarage|garage|carport|tg-platz|autoabstellplatz|parkm[öo]glichkeit",
        r"(ohne|kein(e)?) (park|stell)platz",
    ),
    "has_ev_charging": (
        r"e-?lade|ladestation|wallbox|e-?mobilit|elektroauto|e-?auto|ladeinfrastruktur|lades[äa]ule",
        None,
    ),
    "has_outdoor": (r"balkon|terrasse|loggia|garten|eigengarten", None),
}


def apply_features(listing: Listing, text: str) -> None:
    """Set feature flags found in text. Only upgrades unknown/False values; never guesses False."""
    lowered = text.lower()
    for attribute, (positive, negative) in _FEATURES.items():
        if negative and re.search(negative, lowered):
            if getattr(listing, attribute) is None:
                setattr(listing, attribute, False)
            continue
        if re.search(positive, lowered):
            setattr(listing, attribute, True)
    if re.search(r"k[üu]chenabl[öo]se|abl[öo]se f[üu]r (die )?k[üu]che", lowered):
        add_tag(listing, "Küchenablöse")
    if re.search(r"befristet|befristung", lowered) and not re.search(r"unbefristet", lowered):
        add_tag(listing, "befristet")
    if re.search(r"genossenschaft|finanzierungsbeitrag|eigenmittel", lowered):
        add_tag(listing, "Genossenschaft/Finanzierungsbeitrag")


_HEATING_TYPES = [
    ("Fernwärme", r"fernw[äa]rme"),
    ("Wärmepumpe", r"w[äa]rmepumpe"),
    ("Pellets", r"pellet"),
    ("Gas", r"\bgas"),
    ("Öl", r"[öo]lheizung|heiz[öo]l"),
    ("Fußbodenheizung", r"fu(ß|ss)bodenheizung"),
    ("Elektro", r"elektroheizung|nachtspeicher|infrarotheizung"),
    ("Etagenheizung", r"etagenheizung"),
    ("Zentralheizung", r"zentralheizung"),
]


def detect_heating_type(text: str) -> Optional[str]:
    lowered = text.lower()
    found = [name for name, pattern in _HEATING_TYPES if re.search(pattern, lowered)]
    return ", ".join(found[:3]) if found else None


def apply_energy_from_text(listing: Listing, text: str) -> None:
    if listing.hwb is None:
        match = re.search(r"HWB[^0-9]{0,40}?(\d{1,3}(?:[.,]\d{1,2})?)\s*(kWh|$|\s)", text, re.I)
        if match:
            listing.hwb = parse_number(match.group(1))
    if listing.hwb_class is None:
        match = re.search(r"HWB[^A-Za-z]{0,10}(?:-?\s*Klasse|-?Kl\.)[:\s]*([A-G]\+{0,3})\b", text, re.I)
        if match:
            listing.hwb_class = match.group(1).upper()
    if listing.fgee is None:
        match = re.search(r"fGEE[^0-9]{0,30}?(\d[.,]\d{1,2})", text, re.I)
        if match:
            listing.fgee = parse_number(match.group(1))
    if listing.heating_type is None:
        listing.heating_type = detect_heating_type(text)


def apply_commission_text(listing: Listing, text: Optional[str]) -> None:
    if not text:
        return
    listing.commission_text = text.strip()[:200]
    lowered = text.lower()
    if re.search(r"provisionsfrei|keine provision|abgeber|vermieter (bezahlt|zahlt)|erstauftraggeber|bestellerprinzip", lowered):
        listing.commission = 0.0
        return
    amount = re.search(r"(\d[\d.,]*)\s*(€|eur)", text, re.I)
    if amount:
        listing.commission = parse_number(amount.group(1))


def months_to_amount(text: Optional[str], monthly: Optional[float]) -> Optional[float]:
    """'3 Bruttomonatsmieten' -> 3 * monthly."""
    if not text or not monthly:
        return None
    match = re.search(r"(\d+(?:[.,]\d)?)\s*(brutto)?\s*monats?(mieten|miete|gesamtmieten)", text, re.I)
    if match:
        months = parse_number(match.group(1))
        return round(months * monthly, 2) if months else None
    return None


_DEPOSIT_AMOUNT = re.compile(r"kaution[^0-9a-z]{0,20}(?:von\s*|ca\.?\s*|€\s*|eur\s*)*(\d[\d.,]*)", re.I)


def apply_deposit_from_text(listing: Listing, text: str) -> None:
    """'Kaution: € 1.470,00' or 'Kaution 3 Bruttomonatsmieten' in free text."""
    if listing.deposit is not None or not text:
        return
    by_months = months_to_amount(text, listing.warm_rent or listing.rent_without_heating)
    if by_months:
        listing.deposit = by_months
        return
    match = _DEPOSIT_AMOUNT.search(text)
    if match:
        amount = parse_number(match.group(1))
        if amount and amount >= 100:
            listing.deposit = amount


def add_tag(listing: Listing, tag: str) -> None:
    if tag not in listing.tags:
        listing.tags.append(tag)
