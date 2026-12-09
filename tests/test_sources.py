import json
import unittest

from scraper.models import Listing
from scraper.sources import dibeo, immmo, lawog, weekend

WEEKEND_CARD = """
<div class="realties"><a class="realty mn--realty-row" href="/de/immobilie/charmante-wohnung/OBGC123">
  <img src="//cdn.listing.immobilien/asset/realty/OBGC123/thumb.webp">
  <div class="mn--realty-address">4600 Wels</div>
  <h5 class="mn--realty-title">Charmante Wohnung</h5>
  <div><strong class="mn--realty-data-value">48,61 m<sup>2</sup></strong><br><small class="mn--realty-data-label">Wohnfläche</small></div>
  <div><strong class="mn--realty-data-value">2,5</strong><br><small class="mn--realty-data-label">Zimmer</small></div>
  <div><strong class="mn--realty-data-value">€ 690,00</strong><br><small class="mn--realty-data-label">Bruttomiete</small></div>
</a></div>
<a href="?p=2">2</a>
"""

WEEKEND_DETAIL = """
<h1 class="mn--detail-title">Garten-Wohnung in Steinhaus</h1>
<span class="mn--detail-sub-title">4641 Steinhaus / Oberösterreich</span>
<p>Beschreibung</p><p>Helle Wohnung mit Einbauküche und Kellerabteil.</p><p>Pläne</p>
<ul>
  <li class="list-group-item"><div class="list-label">Bruttomiete</div><div class="list-value">€&nbsp;640,00</div></li>
  <li class="list-group-item"><div class="list-label">Heizkosten</div><div class="list-value">€&nbsp;60,00</div></li>
  <li class="list-group-item"><div class="list-label">Kaution</div><div class="list-value">3 Bruttomonatsmieten</div></li>
  <li class="list-group-item"><div class="list-label">Provision</div><div class="list-value">Gemäß Erstauftraggeberprinzip bezahlt der Abgeber die Provision.</div></li>
  <li class="list-group-item"><div class="list-label">Heizwärmebedarf</div><div class="list-value">31,2 kWh/m<sup>2</sup>a</div></li>
  <li class="list-group-item"><div class="list-label">Heizwärmeklasse</div><div class="list-value">B</div></li>
  <li class="list-group-item"><div class="list-label">Zimmer</div><div class="list-value">2</div></li>
  <li class="list-group-item"><div class="list-label">Wohnfläche</div><div class="list-value">60 m2</div></li>
</ul>
<li class="mn--detail-tag"><div class="list-label">Fernwärme</div></li>
<div id="gallery-item-holder" data-gallery-items='[{"src":"\\/\\/cdn.listing.immobilien\\/a.webp","thumb":"x"}]'></div>
<div id="plans-gallery-item-holder" data-gallery-items='[{"src":"\\/\\/cdn.listing.immobilien\\/plan.webp","thumb":"x"}]'></div>
"""


class WeekendTest(unittest.TestCase):
    def test_search_card(self):
        [listing] = weekend.parse_search_page(WEEKEND_CARD)
        self.assertEqual(listing.source_id, "OBGC123")
        self.assertEqual(listing.url, "https://www.weekend.at/de/immobilie/charmante-wohnung/OBGC123")
        self.assertEqual((listing.zip_code, listing.city), ("4600", "Wels"))
        self.assertEqual((listing.area_m2, listing.rooms, listing.rent_without_heating), (48.61, 2.5, 690.0))

    def test_detail_page(self):
        listing = Listing(source="weekend", source_id="x", url="u", title="")
        weekend.apply_detail_page(listing, WEEKEND_DETAIL)
        self.assertEqual(listing.title, "Garten-Wohnung in Steinhaus")
        self.assertEqual(listing.warm_rent, 700.0)
        self.assertFalse(listing.warm_rent_estimated)
        self.assertEqual(listing.deposit, 1920.0)
        self.assertEqual(listing.commission, 0.0)
        self.assertEqual((listing.hwb, listing.hwb_class), (31.2, "B"))
        self.assertEqual(listing.heating_type, "Fernwärme")
        self.assertTrue(listing.has_kitchen)
        self.assertTrue(listing.has_storage)
        self.assertEqual(listing.description, "Helle Wohnung mit Einbauküche und Kellerabteil.")
        self.assertEqual(
            listing.images,
            [
                {"url": "https://cdn.listing.immobilien/a.webp", "plan": False},
                {"url": "https://cdn.listing.immobilien/plan.webp", "plan": True},
            ],
        )


def dibeo_page(payload: dict) -> str:
    return f'<script id="ng-state" type="application/json">{json.dumps(payload)}</script>'


DIBEO_ITEM = {
    "id": 2260258,
    "projectId": "2260258",
    "minPrice": 926.92,
    "minRoomsCount": 2,
    "minArea": 74.31,
    "title": "Großzügige 2-Zimmer Wohnung",
    "legalForm": "MIETE",
    "description": "Ruhige Lage.<br>Mit Lift",
    "location": {"zip": "4600", "district": "Wels(Stadt)", "municipality": "Wels"},
    "images": [{"title": "wohnzimmer", "domain": "https://asset.dibeo.at", "path": "558/abc"}],
}


class DibeoTest(unittest.TestCase):
    def test_search_items_skip_other_districts(self):
        gmunden = {**DIBEO_ITEM, "id": 1, "location": {"zip": "4810", "district": "Gmunden"}}
        html = dibeo_page({"1": {"b": {"content": [DIBEO_ITEM, gmunden]}}})
        listings = [dibeo.from_search_item(item) for item in dibeo.search_items(html)]
        self.assertEqual([listing.source_id for listing in listings if listing], ["2260258"])
        self.assertEqual(listings[0].image, "https://asset.dibeo.at/558/abc/big-webp/wohnzimmer.webp")
        self.assertEqual(listings[0].description, "Ruhige Lage. Mit Lift")

    def test_detail(self):
        listing = dibeo.from_search_item(DIBEO_ITEM)
        real_estate = {
            "title": "Großzügige 2-Zimmer Wohnung",
            "price": {
                "commission": "Gemäß Erstauftraggeberprinzip bezahlt der Abgeber die Provision.",
                "deposit": {"price": 2780.76},
                "filteredPrices": {"totalGrossCharge": 926.92, "totalGrossRent": 848.92},
            },
            "legalHeating": {"hwb": 119, "hwbClass": "D"},
            "areas": {"livingSpace": 74.31},
            "roomsCount": 2,
            "location": {"street": "Pfarrgasse 15", "zip": "4600", "municipality": "Wels", "latitude": 48.16, "longitude": 14.02},
            "equipment": {"cellar": True, "parking": False},
        }
        html = dibeo_page({"9": {"b": {"realEstate": real_estate}}})
        dibeo.apply_detail(listing, dibeo.detail_real_estate(html))
        self.assertEqual((listing.rent_without_heating, listing.heating_cost, listing.warm_rent), (848.92, 78.0, 926.92))
        self.assertEqual((listing.deposit, listing.commission), (2780.76, 0.0))
        self.assertEqual((listing.hwb, listing.hwb_class), (119.0, "D"))
        self.assertEqual(listing.address, "Pfarrgasse 15, 4600 Wels")
        self.assertTrue(listing.coords_exact)
        self.assertTrue(listing.has_storage)


IMMMO_RESULTS = """
<li data-detail="true" data-realestateuid="1587118656" data-hostname="www.wohnnet.at" class="wrapper-result">
  <p class="result-link"><a href="https://www.immmo.at/detail/1587118656?c=0">Helle 2-Zimmer-Wohnung</a></p>
  <p class="price hide-narrow">€ 694,16</p>
  <p class="result-details">4642 Sattledt / 54m² / <span class="num-rooms">2 Zimmer</span></p>
  <img data-src="https://static.immmo.at/ccf/400/300/645dee4387c38e47c399e0b400e5e37a.jpeg">
</li>
<li data-detail="false" data-realestateuid="9" data-hostname="www.immobilienscout24.at" class="wrapper-result">
  <p class="result-link"><a href="https://www.immobilienscout24.at/expose/1">Schon abgedeckt</a></p>
</li>
<li data-detail="false" data-realestateuid="77" data-hostname="www.immobilien.nachrichten.at" class="wrapper-result">
  <p class="result-link"><a href="https://www.immobilien.nachrichten.at/expose/77">Gemütliche Wohnung</a></p>
  <p class="price">€ 610,-</p>
  <p class="result-details">4614 Marchtrenk / 50m² / <span class="num-rooms">2 Zimmer</span></p>
  <p>#Balkon #Kellerabteil</p>
  <p>Gemütliche Wohnung in ruhiger Lage, Miete inkl. Heizung, Einbauküche vorhanden... [Mehr]</p>
</li>
"""


class ImmmoTest(unittest.TestCase):
    def test_search_page_skips_covered_portals(self):
        listing, external = immmo.parse_search_page(IMMMO_RESULTS)
        self.assertEqual(external.url, "https://www.immobilien.nachrichten.at/expose/77")
        self.assertEqual((external.warm_rent, external.warm_rent_estimated), (610.0, False))
        self.assertTrue(external.has_kitchen and external.has_outdoor and external.has_storage)
        self.assertEqual(external.description, "Gemütliche Wohnung in ruhiger Lage, Miete inkl. Heizung, Einbauküche vorhanden...")
        self.assertEqual(listing.source_id, "1587118656")
        self.assertEqual((listing.zip_code, listing.city, listing.area_m2, listing.rooms), ("4642", "Sattledt", 54.0, 2.0))
        self.assertEqual(listing.rent_without_heating, 694.16)
        self.assertEqual(listing.tags, ["via wohnnet.at"])
        self.assertEqual(listing.image, "https://static.immmo.at/ccf/1600/1200/645dee4387c38e47c399e0b400e5e37a.jpeg")

    def test_detail_reads_description_and_deposit(self):
        listing = immmo.parse_search_page(IMMMO_RESULTS)[0]
        detail = (
            "<h4>Beschreibung</h4>Gesamtmiete inkl. Betriebskosten und Heizung. "
            "Kaution: € 1.470,00. Kellerabteil vorhanden.<h4>Kontakt</h4>"
        )
        immmo.apply_detail_page(listing, detail)
        self.assertEqual(listing.warm_rent, 694.16)
        self.assertFalse(listing.warm_rent_estimated)
        self.assertEqual(listing.deposit, 1470.0)
        self.assertTrue(listing.has_storage)


LAWOG_LIST = """
<div class="kasten ce-object" data-id="12818" data-type="Immobilie">
  <span class="headline">Pilgrimweg 3/9<br>4631 Krenglbach</span>
  <img src="/media/W/350/whg/05670/05670.jpg">
</div>
"""

LAWOG_DETAIL = """
<table><tbody>
<tr><td>Fläche:</td><td><b>61.18 m²</b></td></tr>
<tr><td>Räume:</td><td><b>3</b></td></tr>
<tr><td>Freifläche:</td><td><b>keine </b></td></tr>
<tr><td>KFZ-Platz:</td><td><b>Standplatz </b></td></tr>
<tr><td>Heizung:</td><td><b>Zentralheizung </b></td></tr>
<tr><td>Miete:</td><td><b>€&nbsp;636.80 </b></td></tr>
<tr><td>einmalige Kaution:</td><td><b>€&nbsp;1092.12 </b></td></tr>
<tr><td>HWBsk:</td><td><b>70.00 kWh/m²</b></td></tr>
</tbody></table>
"""


class LawogTest(unittest.TestCase):
    def test_list_and_detail(self):
        [listing] = lawog.parse_list_page(LAWOG_LIST)
        self.assertEqual(listing.url, "https://www.lawog.at/de/wohnungen/immobilie--12818/")
        self.assertEqual(listing.address, "Pilgrimweg 3/9, 4631 Krenglbach")
        self.assertEqual(listing.image, "https://www.lawog.at/media/W/800/whg/05670/05670.jpg")
        lawog.apply_detail_page(listing, LAWOG_DETAIL)
        self.assertEqual((listing.area_m2, listing.rooms, listing.rent_without_heating), (61.18, 3.0, 636.8))
        self.assertEqual((listing.deposit, listing.hwb, listing.heating_type), (1092.12, 70.0, "Zentralheizung"))
        self.assertTrue(listing.has_parking)
        self.assertFalse(listing.has_outdoor)
        self.assertEqual(listing.title, "3-Raum-LAWOG-Wohnung Pilgrimweg 3/9, Krenglbach")
        self.assertIn(lawog.REGISTRATION_TAG, listing.tags)


if __name__ == "__main__":
    unittest.main()
