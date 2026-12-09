import unittest

from scraper.images import set_gallery
from scraper.models import Listing
from scraper.sources.immoscout import _gallery as immoscout_gallery
from scraper.sources.common import (
    discard_implausible_costs,
    finalize_warm_rent,
    infer_rooms,
    passes_final_filter,
)
from scraper.store import merge
from scraper.text_parsing import (
    apply_commission_text,
    apply_energy_from_text,
    apply_features,
    months_to_amount,
    parse_number,
)


def make_listing(**overrides) -> Listing:
    values = {"source": "willhaben", "source_id": "1", "url": "https://example.org", "title": "Wohnung"}
    values.update(overrides)
    return Listing(**values)


class ParseNumberTest(unittest.TestCase):
    def test_austrian_formats(self):
        self.assertEqual(parse_number("€ 1.146,72"), 1146.72)
        self.assertEqual(parse_number("49,1"), 49.1)
        self.assertEqual(parse_number("72.5 kWh/(m²a)"), 72.5)
        self.assertEqual(parse_number("3.558"), 3558.0)
        self.assertIsNone(parse_number("nach Vereinbarung"))


class WarmRentTest(unittest.TestCase):
    def test_adds_known_heating(self):
        listing = make_listing(rent_without_heating=600.0, heating_cost=60.0, area_m2=50.0)
        finalize_warm_rent(listing)
        self.assertEqual(listing.warm_rent, 660.0)
        self.assertFalse(listing.warm_rent_estimated)

    def test_estimates_missing_heating_from_area(self):
        listing = make_listing(rent_without_heating=600.0, area_m2=50.0)
        finalize_warm_rent(listing)
        self.assertEqual(listing.warm_rent, 655.0)
        self.assertTrue(listing.warm_rent_estimated)

    def test_keeps_rent_when_heating_included(self):
        listing = make_listing(rent_without_heating=700.0, area_m2=50.0)
        finalize_warm_rent(listing, "Miete inkl. Heizkosten und Betriebskosten")
        self.assertEqual(listing.warm_rent, 700.0)
        self.assertFalse(listing.warm_rent_estimated)


class FilterTest(unittest.TestCase):
    def test_rejects_rooms_and_short_stays(self):
        self.assertFalse(passes_final_filter(make_listing(title="Monteurzimmer in Wels", rooms=2.0, area_m2=40.0)))
        self.assertFalse(passes_final_filter(make_listing(rooms=2.0, area_m2=20.0)))
        self.assertFalse(passes_final_filter(make_listing(rooms=4.0, area_m2=60.0)))
        self.assertTrue(passes_final_filter(make_listing(rooms=2.0, area_m2=55.0, warm_rent=780.0)))

    def test_infers_rooms_from_title(self):
        listing = make_listing(title="Helle 2,5-Zimmer-Wohnung mit Loggia")
        infer_rooms(listing)
        self.assertEqual(listing.rooms, 2.5)


class CostTest(unittest.TestCase):
    def test_deposit_in_months(self):
        self.assertEqual(months_to_amount("3 Bruttomonatsmieten", 700.0), 2100.0)

    def test_commission_free_by_ordering_principle(self):
        listing = make_listing()
        apply_commission_text(listing, "Gemäß Erstauftraggeberprinzip bezahlt der Abgeber die Provision.")
        self.assertEqual(listing.commission, 0.0)

    def test_drops_mistyped_deposit(self):
        listing = make_listing(warm_rent=749.0, deposit=24370.0)
        discard_implausible_costs(listing)
        self.assertIsNone(listing.deposit)


class FeatureTest(unittest.TestCase):
    def test_detects_features_and_energy(self):
        listing = make_listing()
        text = "Einbauküche, Kellerabteil, Tiefgaragenplatz mit Wallbox. HWB 45 kWh/m²a, HWB-Klasse B, fGEE 0,85, Fernwärme"
        apply_features(listing, text)
        apply_energy_from_text(listing, text)
        self.assertTrue(listing.has_kitchen)
        self.assertTrue(listing.has_storage)
        self.assertTrue(listing.has_parking)
        self.assertTrue(listing.has_ev_charging)
        self.assertEqual(listing.hwb, 45.0)
        self.assertEqual(listing.hwb_class, "B")
        self.assertEqual(listing.fgee, 0.85)
        self.assertEqual(listing.heating_type, "Fernwärme")

    def test_kitchen_means_fitted_kitchen(self):
        cases = {
            "Separate Küche und Wohnküche, Bad mit Wanne": None,
            "Einbauküche vorhanden": True,
            "Küche mit allen Elektrogeräten": True,
            "Die Wohnung ist teilmöbliert": True,
            "unmöbliert, ohne Küche": False,
            "Küche muss vom Mieter selbst eingebracht werden": False,
        }
        for text, expected in cases.items():
            listing = make_listing()
            apply_features(listing, text)
            self.assertIs(listing.has_kitchen, expected, text)

    def test_unknown_stays_unknown(self):
        listing = make_listing()
        apply_features(listing, "Schöne helle Wohnung")
        self.assertIsNone(listing.has_parking)


class GalleryTest(unittest.TestCase):
    def test_dedupes_and_moves_floor_plans_last(self):
        listing = make_listing()
        set_gallery(listing, [("https://x/plan.jpg", True), ("https://x/a.jpg", False), ("https://x/a.jpg", False), ("https://x/b.jpg", False)])
        self.assertEqual([image["url"] for image in listing.images], ["https://x/a.jpg", "https://x/b.jpg", "https://x/plan.jpg"])
        self.assertTrue(listing.images[-1]["plan"])
        self.assertEqual(listing.image, "https://x/a.jpg")

    def test_immoscout_picks_widest_rendition(self):
        base = "https://pictures.immobilienscout24.de/dims3/S3/quality/80/legacy_thumbnail/{}/format/webp/https://s3/pic-1"
        html = (
            '<div data-testid="photogallery">'
            f'<source srcset="{base.format("786x442.1")} 1x, {base.format("2046x1155.9")} 2x">'
            f'<img alt="Detaillierter Grundriss einer Wohnung" src="{base.format("786x442.1")}">'
            "</div>"
        )
        self.assertEqual(list(immoscout_gallery(html)), [(base.format("2046x1155.9"), True)])


class StoreTest(unittest.TestCase):
    def test_keeps_first_seen_and_only_deactivates_healthy_sources(self):
        previous = {
            "listings": [
                {"key": "willhaben:1", "source": "willhaben", "first_seen": "2026-12-01T06:00:00+00:00",
                 "last_seen": "2026-12-08T18:00:00+00:00", "warm_rent": 700.0, "active": True},
                {"key": "immowelt:9", "source": "immowelt", "first_seen": "2026-12-02T06:00:00+00:00",
                 "last_seen": "2026-12-08T18:00:00+00:00", "warm_rent": 650.0, "active": True},
                {"key": "willhaben:2", "source": "willhaben", "first_seen": "2026-12-03T06:00:00+00:00",
                 "last_seen": "2026-12-08T18:00:00+00:00", "warm_rent": 690.0, "active": True},
            ]
        }
        scraped = [{"key": "willhaben:1", "source": "willhaben", "warm_rent": 680.0}]
        merged = {item["key"]: item for item in merge(previous, scraped, {"willhaben"}, "2026-12-09T06:00:00+00:00")}
        self.assertEqual(merged["willhaben:1"]["first_seen"], "2026-12-01T06:00:00+00:00")
        self.assertEqual(merged["willhaben:1"]["price_history"][-1]["warm_rent"], 680.0)
        self.assertFalse(merged["willhaben:2"]["active"])
        self.assertTrue(merged["immowelt:9"]["active"])


if __name__ == "__main__":
    unittest.main()
