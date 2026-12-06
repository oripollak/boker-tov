"""Exercise the exact hourly policy without Pillow or a Home Assistant instance."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

C = Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'
sys.path.append(str(C))
from calendar_layer import TZ, ZmanimConfig, range_lines
from shabbat_mode import shabbat_bounds, shabbat_display_bounds, shabbat_view, shabbat_for_refresh
from runtime_settings import RuntimeSettings, initial_desired


class ShabbatHourlyTest(unittest.TestCase):
    def test_next_shabbat(self):
        day = date(2026, 11, 28)
        entry, exit = shabbat_bounds(day)
        start, end = shabbat_display_bounds(day)
        self.assertEqual((entry.strftime('%H:%M'), exit.strftime('%H:%M')), ('16:15', '17:15'))
        self.assertEqual((start.strftime('%H:%M'), end.strftime('%H:%M')), ('16:00', '18:00'))
        self.assertIn('16:15', range_lines(day, ZmanimConfig())[0])
        self.assertIn('17:15', range_lines(day, ZmanimConfig())[0])
        self.assertFalse(shabbat_view(start - timedelta(seconds=1)))
        self.assertTrue(shabbat_view(start))
        self.assertTrue(shabbat_view(end - timedelta(seconds=1)))
        self.assertFalse(shabbat_view(end))

    def test_every_week_and_custom_offsets(self):
        # Five years of Israel seasonal/DST variation, two configurations.
        for week in range(261):
            day = date(2026, 1, 3) + timedelta(weeks=week)
            for cfg in (ZmanimConfig(), ZmanimConfig(candle_minutes=40, havdalah_angle=9)):
                with self.subTest(day=day, cfg=cfg):
                    entry, exit = shabbat_bounds(day, cfg)
                    start, end = shabbat_display_bounds(day, cfg)
                    self.assertEqual((start.minute, start.second, end.minute, end.second), (0, 0, 0, 0))
                    self.assertLessEqual(start, entry)
                    self.assertLess(entry - start, timedelta(hours=1))
                    self.assertGreaterEqual(end, exit)
                    self.assertLess(end - exit, timedelta(hours=1))
                    self.assertFalse(shabbat_view(start - timedelta(seconds=1), cfg))
                    self.assertTrue(shabbat_view(start, cfg))
                    self.assertTrue(shabbat_view(end - timedelta(seconds=1), cfg))
                    self.assertFalse(shabbat_view(end, cfg))
                    self.assertTrue(shabbat_view(start.astimezone(timezone.utc), cfg))
                    self.assertFalse(shabbat_view(end.astimezone(timezone.utc), cfg))

    def test_exact_hours_and_missing_solar_crossing(self):
        start = datetime(2026, 11, 27, 16, tzinfo=TZ)
        end = datetime(2026, 11, 28, 18, tzinfo=TZ)
        day = end.date()
        with patch('shabbat_mode.shabbat_bounds', return_value=(start, end)):
            self.assertEqual(shabbat_display_bounds(day), (start, end))
        with patch('shabbat_mode.shabbat_bounds', return_value=(None, None)):
            self.assertEqual(shabbat_display_bounds(day), (None, None))
            self.assertFalse(shabbat_view(start))

    def test_variable_refresh_shabbat(self):
        day=date(2026,11,28)
        entry,end=shabbat_bounds(day)
        for period in (15,30,60,120,180):
            cfg=initial_desired(RuntimeSettings()).revised(content_minutes=period)
            slots=[]
            for offset in (-1,0):
                start=datetime.combine(day+timedelta(days=offset),datetime.min.time(),TZ).replace(hour=6)
                for minute in range(0,(18 if offset==-1 else 14)*60,period):
                    slots.append(start+timedelta(minutes=minute))
            before=max(t for t in slots if t<=entry)
            after=min(t for t in slots if t>=end)
            for t in slots:
                self.assertEqual(shabbat_for_refresh(t,cfg),before<=t<after,(period,t))

    def test_non_shabbat_and_naive_timestamp(self):
        for offset in (0, 1, 2, 3, 6):
            t = datetime(2026, 11, 23, 12, tzinfo=TZ) + timedelta(days=offset)
            self.assertFalse(shabbat_view(t))
        with self.assertRaises(ValueError):
            shabbat_view(datetime(2026, 11, 28, 12))
        with self.assertRaises(ValueError):
            shabbat_bounds(date(2026, 11, 29))


if __name__ == '__main__':
    unittest.main()
