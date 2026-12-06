"""Timestamped battery telemetry; normal Wi-Fi sleep is not a zero reading."""
from math import isfinite

MAX_AGE_SECONDS = 2 * 3600


class BatteryCache:
    def __init__(self):
        self.timestamp = None
        self.percent = None
        self.last_good = None

    @staticmethod
    def parse(value, now):
        try:
            stamp, raw = str(value).split(":", 1)
            stamp = int(stamp)
            if stamp <= 0 or stamp > now.timestamp() + 5:
                return
            percent = None if raw == "invalid" else float(raw)
            if percent is not None and (not isfinite(percent) or not 0 <= percent <= 100):
                return
        except (TypeError, ValueError, OverflowError):
            return
        return stamp, percent

    def restore_last_good(self, value, now):
        sample = self.parse(value, now)
        if sample is not None and sample[1] is not None and (self.last_good is None or sample[0] > self.last_good[0]):
            self.last_good = sample

    def dump_last_good(self):
        stamp, percent = self.last_good
        return f"{stamp}:{percent}"

    def ingest(self, value, now):
        # Unknown/unavailable during planned radio sleep must not discard the sample.
        sample = self.parse(value, now)
        if sample is None:
            return
        stamp, percent = sample
        if self.timestamp is not None and stamp <= self.timestamp:
            return
        self.timestamp = stamp
        self.percent = percent
        if percent is not None and (self.last_good is None or stamp > self.last_good[0]):
            self.last_good = sample

    def snapshot(self, now, *, max_age=MAX_AGE_SECONDS):
        if self.timestamp is None or not -5 <= now.timestamp() - self.timestamp <= max_age:
            return None
        return self.percent
