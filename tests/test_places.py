import unittest

from scraper import places


class PlaceTest(unittest.TestCase):
    def test_wels_quarters_are_wels(self):
        self.assertEqual(places.place_of("Wels Bernardin"), "Wels")
        self.assertEqual(places.place_of("Wels-Lichtenegg"), "Wels")
        self.assertEqual(places.place_of("Wels"), "Wels")

    def test_spellings_are_merged(self):
        self.assertEqual(places.place_of("Edt"), "Edt bei Lambach")
        self.assertEqual(places.place_of("Wimsbach"), "Bad Wimsbach-Neydharting")
        self.assertEqual(places.place_of("4724 KIRCHBERG"), "Kirchberg")
        self.assertEqual(places.place_of("Sankt Agatha"), "St. Agatha")
        self.assertEqual(places.place_of("  Bad   Schallerbach "), "Bad Schallerbach")
        self.assertIsNone(places.place_of(None))


class DistrictTest(unittest.TestCase):
    def test_district_by_postcode(self):
        self.assertEqual(places.district_of("4600", "Wels"), "Wels")
        self.assertEqual(places.district_of("4632", "Pichl bei Wels"), "Wels-Land")
        self.assertEqual(places.district_of("4701", "Bad Schallerbach"), "Grieskirchen")
        self.assertIsNone(places.district_of("1010", "Wien"))
        self.assertIsNone(places.district_of(None, None))

    def test_place_overrides_shared_postcode(self):
        self.assertEqual(places.district_of("4600", "Thalheim bei Wels"), "Wels-Land")

    def test_assign_sets_both_fields(self):
        records = [{"zip_code": "4701", "city": "Bad Schallerbach"}]
        places.assign(records)
        self.assertEqual(records[0]["district"], "Grieskirchen")
        self.assertEqual(records[0]["place"], "Bad Schallerbach")
