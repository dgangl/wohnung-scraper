import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from scraper import config, next_run

VIENNA = ZoneInfo("Europe/Vienna")


def vienna(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=VIENNA)


class NextRunTest(unittest.TestCase):
    def test_daytime_runs_every_quarter_hour(self):
        self.assertEqual(next_run.next_start(vienna(9, 14, 7)), vienna(9, 14, 22))

    def test_last_evening_run_waits_for_the_morning(self):
        self.assertEqual(next_run.next_start(vienna(9, 22, 52)), vienna(10, 6))

    def test_run_after_midnight_waits_for_the_same_morning(self):
        self.assertEqual(next_run.next_start(vienna(10, 1, 30)), vienna(10, 6))

    def test_wait_counts_from_the_run_start_and_never_goes_negative(self):
        started = vienna(9, 14, 7)
        self.assertEqual(next_run.seconds_to_wait(started, started + timedelta(minutes=5)), 600)
        self.assertEqual(next_run.seconds_to_wait(started, started + timedelta(minutes=20)), 0)

    def test_night_wait_is_split_below_the_job_time_limit(self):
        started = vienna(9, 22, 52)
        wait = next_run.seconds_to_wait(started, started + timedelta(minutes=5))
        self.assertEqual(wait, config.MAX_WAIT_SECONDS)
        hop = started + timedelta(minutes=5, seconds=wait)
        self.assertEqual(next_run.seconds_to_wait(hop, hop), (vienna(10, 6) - hop).total_seconds())

    def test_daytime_hours(self):
        self.assertTrue(next_run.is_daytime(vienna(9, 6)))
        self.assertTrue(next_run.is_daytime(vienna(9, 22, 59)))
        self.assertFalse(next_run.is_daytime(vienna(9, 23)))
        self.assertFalse(next_run.is_daytime(vienna(10, 5, 59)))
