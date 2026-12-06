from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
sys.path.append(str(Path(__file__).resolve().parents[1]/'custom_components'/'trmnl_family_screen'))
from runtime_settings import RuntimeSettings, initial_desired, TZ


class RuntimeSettingsTest(unittest.TestCase):
    def test_friday_midnight_and_default(self):
        original=RuntimeSettings(gain_milli=2015,offset_mv=-10)
        desired=initial_desired(original)
        self.assertEqual(desired.revision,1)
        self.assertEqual((desired.gain_milli,desired.offset_mv),(2015,-10))
        self.assertFalse(original.active(datetime(2026,11,27,20,tzinfo=TZ)))
        for h in range(20,24):
            self.assertTrue(desired.active(datetime(2026,11,27,h,tzinfo=TZ)))
        midnight=datetime(2026,11,28,0,tzinfo=TZ)
        self.assertFalse(desired.active(midnight))
        self.assertEqual(desired.next_wake(midnight),midnight+timedelta(hours=6))
        self.assertFalse(desired.active(datetime(2026,11,28,20,tzinfo=TZ)))
        self.assertEqual(initial_desired(desired),desired)

    def test_wire_validation_and_roundtrip(self):
        cfg=initial_desired(RuntimeSettings()).revised(clock_minutes=5,deep_sleep=False)
        self.assertEqual(RuntimeSettings.parse(cfg.wire()),cfg)
        for raw in ('unknown','v9'+cfg.wire()[2:],cfg.wire().replace('06-24','24-24'),
                    cfg.wire().replace('|2000|','|1000|'),cfg.wire()+'|0',
                    cfg.wire().replace('|5|','|3|'),cfg.wire().replace('|0|5|','|-301|5|')):
            with self.assertRaises(ValueError):
                RuntimeSettings.parse(raw)
        self.assertEqual(cfg.clock_time(datetime(2026,11,27,22,17,tzinfo=TZ)).minute,15)

    def test_content_periods(self):
        for period in (15,30,60,120,180):
            cfg=initial_desired(RuntimeSettings()).revised(content_minutes=period)
            self.assertEqual(RuntimeSettings.parse(cfg.wire()),cfg)
            wake=datetime(2026,11,27,6,tzinfo=TZ)
            slots=[]
            for minute in range(18*60):
                now=wake+timedelta(minutes=minute)
                expected=wake+timedelta(minutes=minute//period*period)
                self.assertEqual(cfg.frame_start(now),int(expected.timestamp()))
                if not slots or slots[-1]!=cfg.slot(now):
                    slots.append(cfg.slot(now))
            self.assertEqual(len(slots),1080//period)
            self.assertEqual(cfg.next_refresh(wake+timedelta(hours=17,minutes=59)),datetime(2026,11,28,6,tzinfo=TZ))
        with self.assertRaises(ValueError):
            RuntimeSettings(content_minutes=17)

    def test_standard_wakes_across_dst(self):
        cfg=initial_desired(RuntimeSettings())
        for day,hours in ((datetime(2026,3,26,20,tzinfo=TZ),9),
                          (datetime(2026,10,24,20,tzinfo=TZ),11)):
            self.assertEqual(cfg.next_wake(day).timestamp()-day.timestamp(),hours*3600)

    def test_cadence_continues_through_dst(self):
        for wake_hour, start in ((2, datetime(2026, 3, 27, 0, tzinfo=timezone.utc)),
                                 (1, datetime(2026, 10, 24, 22, tzinfo=timezone.utc))):
            for period in (15, 30, 60, 120, 180):
                cfg = RuntimeSettings(week=(f'{wake_hour:02d}-20',) * 7, content_minutes=period)
                self.assertEqual(cfg.next_wake(start - timedelta(minutes=1)).timestamp(), start.timestamp())
                for minute in range(360):
                    now = start + timedelta(minutes=minute)
                    expected = start + timedelta(minutes=minute // period * period)
                    self.assertTrue(cfg.active(now))
                    self.assertEqual(cfg.frame_start(now), int(expected.timestamp()))


if __name__=='__main__':
    unittest.main()
