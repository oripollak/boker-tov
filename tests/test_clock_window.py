"""Check that the clock renderer can refresh through the panel's byte-aligned window."""

from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageChops, ImageDraw

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "trmnl_family_screen"
sys.path.append(str(COMPONENT))

from layout import CLOCK_WINDOW, FamilyScreen, ISRAEL, shabbat_display_bounds, shabbat_view
from transport import frame_attributes


class ClockWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fonts = COMPONENT / "fonts"
        cls.screen = FamilyScreen(fonts / "NotoSansHebrew-Regular.ttf", fonts / "NotoSansHebrew-Bold.ttf")

    def test_each_minute_fits_in_panel_window(self):
        def face(now):
            image = Image.new("L", (217, 148), 255)
            self.screen.clock_face(ImageDraw.Draw(image), now)
            return self.screen.monochrome(image)

        start = datetime(2026, 11, 25, 0, 0, tzinfo=ISRAEL)
        previous = face(start)
        x0, y0, x1, y1 = CLOCK_WINDOW
        for minute in range(1, 12 * 60 + 1):
            now = start + timedelta(minutes=minute)
            current = face(now)
            bounds = ImageChops.difference(previous, current).getbbox()
            self.assertIsNotNone(bounds, now)
            left, top, right, bottom = bounds
            self.assertTrue(x0 <= left and y0 <= top and right <= x1 and bottom <= y1, (now, bounds))
            self.assertEqual(self.screen.refresh_clock(previous, now).tobytes(), current.tobytes())
            previous = current

    def test_shabbat_transition_requires_full_hourly_snapshot(self):
        start,end = shabbat_display_bounds(datetime(2026,11,28,tzinfo=ISRAEL).date())
        payload = {"children":[{"name":"תלמיד","lessons":[{"period":1,"name":"חשבון"}]}],
                   "portion":{"name":"וישלח","summary":"יעקב פוגש את עשו."}}
        for boundary, active in ((start,True),(end,False)):
            before=boundary-timedelta(minutes=1)
            self.assertEqual(shabbat_view(boundary),active)
            previous=self.screen.render(payload,before)
            clock_only=self.screen.refresh_clock(previous,boundary)
            full=self.screen.render(payload,boundary)
            self.assertEqual(previous.crop((217,0,800,480)).tobytes(),clock_only.crop((217,0,800,480)).tobytes())
            self.assertNotEqual(clock_only.crop((217,0,800,480)).tobytes(),full.crop((217,0,800,480)).tobytes())

    def test_transport_marks_each_block_with_the_same_quarter(self):
        now = datetime(2026, 11, 27, 10, 0, tzinfo=ISRAEL)
        frame = self.screen.render({}, now)
        quarter = int(now.timestamp()) // 900
        identifier, parts = frame_attributes(frame.tobytes(), quarter)
        self.assertEqual(len(parts), 4)
        for part in parts.values():
            self.assertEqual(part[:22], f"{identifier}:{quarter:08x}:")
            self.assertLess(len(part), 16384)


if __name__ == "__main__":
    unittest.main()
