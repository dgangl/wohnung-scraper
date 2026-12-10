import base64
import json
import os
import tempfile
import unittest

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from scraper import dedup, notify, store
from scraper.http_client import PageCache

RUN_AT = "2026-12-09T12:00:00+00:00"
EARLIER = "2026-12-09T11:45:00+00:00"


def record(**fields):
    base = {
        "key": "willhaben:1",
        "source": "willhaben",
        "title": "Wohnung",
        "zip_code": "4632",
        "area_m2": 57.65,
        "warm_rent": 772.18,
        "rent_without_heating": 708.76,
        "rooms": 2.0,
        "city": "Pichl bei Wels",
        "first_seen": RUN_AT,
        "active": True,
    }
    base.update(fields)
    return base


class DedupTest(unittest.TestCase):
    def test_same_flat_on_two_portals_with_different_titles(self):
        lawog = record(key="lawog:1", source="lawog", title="2-Raum-LAWOG-Wohnung Innbachtalstr.43/8", address="Innbachtalstr.43/8, 4632 Pichl bei Wels")
        willhaben = record(title="geförderte 2-Raum-Wohnung in Pichl mit Loggia", address="Innbachtalstr. 43/8")
        self.assertTrue(dedup.same_flat(lawog, willhaben))

    def test_same_house_number_merges_despite_small_price_difference(self):
        first = record(key="lawog:2", source="lawog", area_m2=60.5, warm_rent=888.52, address="Siebenbürgerstr.13/8, 4600 Wels")
        second = record(area_m2=60.63, warm_rent=890.43, address="Siebenbürgerstr.13")
        self.assertTrue(dedup.same_flat(first, second))

    def test_single_rent_close_but_not_equal_is_another_flat(self):
        first = record(key="weekend:1", source="weekend", area_m2=45.96, warm_rent=784.95, warm_rent_estimated=True, rent_without_heating=734.39)
        second = record(area_m2=46.0, warm_rent=793.08, rent_without_heating=735.0, address="Konrad-Meindl-Straße")
        self.assertFalse(dedup.same_flat(first, second))

    def test_different_streets_are_different_flats(self):
        first = record(key="immoscout24:1", source="immoscout24", address="Rablstrasse 3")
        second = record(address="Kreuzweg 1")
        self.assertFalse(dedup.same_flat(first, second))

    def test_same_portal_twice_stays_apart(self):
        self.assertFalse(dedup.same_flat(record(key="willhaben:2"), record()))

    def test_groups_share_one_key(self):
        records = [
            record(key="lawog:1", source="lawog", title="LAWOG Wohnung"),
            record(title="Geförderte Wohnung"),
            record(key="willhaben:3", title="Andere", area_m2=40.0),
        ]
        dedup.assign_groups(records)
        self.assertEqual(records[0]["dedup_key"], records[1]["dedup_key"])
        self.assertNotEqual(records[0]["dedup_key"], records[2]["dedup_key"])


class FreshFlatsTest(unittest.TestCase):
    def test_new_listing_of_known_flat_is_not_fresh(self):
        listings = [
            record(key="lawog:1", source="lawog", dedup_key="a", first_seen=EARLIER),
            record(dedup_key="a"),
            record(key="willhaben:9", dedup_key="b"),
        ]
        self.assertEqual([flat["key"] for flat in notify.fresh_flats(listings, RUN_AT)], ["willhaben:9"])


class MatchingTest(unittest.TestCase):
    def test_uses_synced_filters(self):
        filters = {**notify.load_filters("missing.json"), "maxRent": 700}
        self.assertFalse(notify.matches(record(), filters))
        self.assertTrue(notify.matches(record(warm_rent=690), filters))
        self.assertFalse(notify.matches(record(warm_rent=690, rooms=3.0), {**filters, "roomOptions": ["2"]}))
        self.assertFalse(notify.matches(record(warm_rent=690), {**filters, "requiredFeatures": ["has_parking"]}))

    def test_area_range(self):
        filters = {**notify.load_filters("missing.json"), "maxRent": 900}
        self.assertTrue(notify.matches(record(area_m2=58), filters))
        self.assertFalse(notify.matches(record(area_m2=72), filters))
        self.assertTrue(notify.matches(record(area_m2=72), {**filters, "maxAreaM2": 75}))
        self.assertFalse(notify.matches(record(area_m2=58), {**filters, "minAreaM2": 60}))
        self.assertTrue(notify.matches(record(area_m2=None), {**filters, "minAreaM2": 60}))

    def test_empty_district_and_place_lists_allow_everything(self):
        filters = {**notify.load_filters("missing.json"), "maxRent": 900}
        flat = record(district="Grieskirchen", place="Bad Schallerbach")
        self.assertTrue(notify.matches(flat, filters))
        self.assertTrue(notify.matches(flat, {**filters, "districts": ["Grieskirchen"]}))
        self.assertFalse(notify.matches(flat, {**filters, "districts": ["Wels"]}))
        self.assertTrue(notify.matches(flat, {**filters, "places": ["Bad Schallerbach", "Wels"]}))
        self.assertFalse(notify.matches(flat, {**filters, "places": ["Wels"]}))
        both = {**filters, "districts": ["Wels", "Wels-Land"], "places": ["Bad Schallerbach"]}
        self.assertTrue(notify.matches(flat, both))
        self.assertTrue(notify.matches(record(district="Wels-Land", place="Lambach"), both))
        self.assertFalse(notify.matches(record(district="Grieskirchen", place="Gallspach"), both))

    def test_reads_filters_from_sync_state(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"filters": {"values": {"maxRent": 650, "sort": "price"}, "at": EARLIER}}, handle)
        self.addCleanup(os.remove, handle.name)
        filters = notify.load_filters(handle.name)
        self.assertEqual(filters["maxRent"], 650)
        self.assertNotIn("sort", filters)


class MessageTest(unittest.TestCase):
    def test_single_flat(self):
        [message] = notify.build_messages([record(dedup_key="a", distance_km=12.345, warm_rent=772.18)])
        self.assertEqual(message["title"], "Neue Wohnung: 2 Zi · 58 m² · Pichl bei Wels")
        self.assertTrue(message["body"].startswith("€ 772 warm · 12,3 km zum Büro"))
        self.assertEqual(message["url"], "./#flat=willhaben:1")

    def test_many_flats_become_one_summary(self):
        flats = [record(key=f"willhaben:{index}", dedup_key=str(index), warm_rent=1200) for index in range(5)]
        [message] = notify.build_messages(flats)
        self.assertEqual(message["title"], "5 neue Wohnungen")
        self.assertIn("€ 1.200 warm", message["body"])
        self.assertTrue(message["body"].endswith("und 2 weitere"))


class VapidTest(unittest.TestCase):
    def test_subject_is_accepted_by_py_vapid(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from py_vapid import Vapid02

        subject = notify._vapid_subject("https://dgangl.github.io/wohnung-scraper/")
        self.assertEqual(subject, "https://dgangl.github.io")
        vapid = Vapid02()
        vapid.private_key = ec.generate_private_key(ec.SECP256R1())
        headers = vapid.sign({"sub": subject, "aud": "https://web.push.apple.com"})
        self.assertIn("vapid", headers["Authorization"])


class SealedSubscriptionTest(unittest.TestCase):
    def test_opens_what_the_app_seals(self):
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subscription = {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": "x", "auth": "y"}}
        content_key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
        oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
        sealed = {
            "key": base64.b64encode(private_key.public_key().encrypt(content_key, oaep)).decode(),
            "iv": base64.b64encode(iv).decode(),
            "data": base64.b64encode(AESGCM(content_key).encrypt(iv, json.dumps(subscription).encode(), None)).decode(),
        }
        pem = private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        self.assertEqual(notify.open_sealed(sealed, pem), subscription)


class StoreChangeTest(unittest.TestCase):
    def test_only_timestamps_changed(self):
        previous = {"updated_at": EARLIER, "listings": [record(last_seen=EARLIER)]}
        current = {"updated_at": RUN_AT, "listings": [record(last_seen=RUN_AT)]}
        self.assertFalse(store.has_real_changes(previous, current))
        current["listings"][0]["warm_rent"] = 700
        self.assertTrue(store.has_real_changes(previous, current))

    def test_refresh_after_hours(self):
        self.assertFalse(store.is_older_than({"updated_at": EARLIER}, RUN_AT, 2))
        self.assertTrue(store.is_older_than({"updated_at": "2026-12-09T09:00:00+00:00"}, RUN_AT, 2))


class PageCacheTest(unittest.TestCase):
    def test_round_trip_and_expiry(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = PageCache(directory, max_age_seconds=60)
            cache.put("https://example.org/a", "<html>ä</html>")
            self.assertEqual(cache.get("https://example.org/a"), "<html>ä</html>")
            self.assertIsNone(PageCache(directory, max_age_seconds=-1).get("https://example.org/a"))
            self.assertIsNone(cache.get("https://example.org/b"))


if __name__ == "__main__":
    unittest.main()
