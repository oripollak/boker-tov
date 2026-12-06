from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from PIL import ImageChops

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "trmnl_family_screen"
sys.path.append(str(COMPONENT))
from battery import BatteryCache
from layout import BATTERY_BOX, preferred_renderer, CLOCK_WINDOW, ISRAEL


class BatteryTest(unittest.TestCase):
    def test_cache(self):
        now = datetime(2026, 11, 25, 8, tzinfo=timezone.utc)
        c = BatteryCache()
        stamp = int(now.timestamp())
        self.assertIsNone(c.snapshot(now))
        c.ingest(f"{stamp}:72", now)
        for raw in ("unknown", "unavailable", f"{stamp}:100", f"{stamp-1}:0", f"{stamp+100}:50", "bad"):
            c.ingest(raw, now)
        self.assertEqual(c.snapshot(now+timedelta(hours=1)), 72)
        self.assertIsNone(c.snapshot(now+timedelta(hours=3)))
        c.ingest(f"{stamp+3600}:invalid", now+timedelta(hours=1))
        self.assertIsNone(c.snapshot(now+timedelta(hours=1)))
        for raw in ("nan", "inf", "101", "-1"):
            c.ingest(f"{stamp+7200}:{raw}", now+timedelta(hours=2))
            self.assertIsNone(c.snapshot(now+timedelta(hours=2)))
        c.ingest(f"{stamp+7200}:0", now+timedelta(hours=2))
        self.assertEqual(c.snapshot(now+timedelta(hours=2)), 0)

    def test_last_good_survives_invalid_sample_and_restart(self):
        now = datetime(2026, 11, 25, 8, tzinfo=timezone.utc)
        cache = BatteryCache()
        cache.ingest(f"{int(now.timestamp())}:77", now)
        later = now + timedelta(hours=3)
        cache.ingest(f"{int(later.timestamp())}:invalid", later)
        self.assertIsNone(cache.snapshot(later))
        restarted = BatteryCache()
        restarted.restore_last_good(cache.dump_last_good(), later)
        self.assertEqual(restarted.last_good, (int(now.timestamp()), 77))
        self.assertIsNone(restarted.snapshot(later))

    def test_icon_changes_only_corner(self):
        r = preferred_renderer(COMPONENT/"fonts")
        now = datetime(2026, 11, 25, 8, 17, tzinfo=ISRAEL)
        base = r.render({}, now)
        for percent in (0, 5, 72, 100, None):
            image = r.render({"battery_percent": percent}, now)
            bounds = ImageChops.difference(base.convert("L"), image.convert("L")).getbbox()
            self.assertIsNotNone(bounds)
            self.assertTrue(BATTERY_BOX[0] <= bounds[0] and BATTERY_BOX[1] <= bounds[1]
                            and bounds[2] <= BATTERY_BOX[2] and bounds[3] <= BATTERY_BOX[3], bounds)
            self.assertEqual(base.crop(CLOCK_WINDOW).tobytes(), image.crop(CLOCK_WINDOW).tobytes())

    def test_footer_only_reserves_intersecting_rows(self):
        r = preferred_renderer(COMPONENT/"fonts")
        self.assertEqual(r.footer_width(398, 42, True), 760)
        self.assertLess(r.footer_width(451, 20, True), 760)
        self.assertEqual(r.footer_width(471, 8, True), 760)


if __name__ == "__main__":
    unittest.main()
