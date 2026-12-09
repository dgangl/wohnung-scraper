"""When the workflow starts its next run: python -m scraper.next_run daytime | wait <started epoch>"""

import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from scraper import config

_ZONE = ZoneInfo(config.SCRAPE_TIMEZONE)


def is_daytime(moment: datetime) -> bool:
    return config.SCRAPE_FIRST_HOUR <= moment.astimezone(_ZONE).hour <= config.SCRAPE_LAST_HOUR


def next_start(started: datetime) -> datetime:
    """A quarter hour after this run started; at night the first run of the next morning."""
    candidate = started + timedelta(minutes=config.SCRAPE_INTERVAL_MINUTES)
    if is_daytime(candidate):
        return candidate
    local = candidate.astimezone(_ZONE)
    morning = local.replace(hour=config.SCRAPE_FIRST_HOUR, minute=0, second=0, microsecond=0)
    if local.hour > config.SCRAPE_LAST_HOUR:
        morning = (morning + timedelta(days=1)).replace(hour=config.SCRAPE_FIRST_HOUR)
    return morning


def seconds_to_wait(started: datetime, now: datetime) -> int:
    remaining = (next_start(started) - now).total_seconds()
    return int(min(max(remaining, 0), config.MAX_WAIT_SECONDS))


def run(argv) -> int:
    now = datetime.now(timezone.utc)
    if argv == ["daytime"]:
        print("true" if is_daytime(now) else "false")
        return 0
    if len(argv) == 2 and argv[0] == "wait":
        print(seconds_to_wait(datetime.fromtimestamp(int(argv[1]), timezone.utc), now))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
