from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest
sys.path.append(str(Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'))
from health_monitor import BatteryMonitor, DeliveryMonitor, TZ


def at(hour, minute=10, day=26):
    return datetime(2026, 11, day, hour, minute, tzinfo=TZ)


def token(now):
    return f'abcdef012345:{int(now.timestamp())//3600:08x}'


class DeliveryTest(unittest.TestCase):
    def test_distinct_hours_startup_grace_late_recovery(self):
        m = DeliveryMonitor()
        self.assertIsNone(m.observe(at(8), token(at(8)), None, None))
        for minute in (0, 9, 10, 11, 59):
            t = at(9, minute)
            self.assertIsNone(m.observe(t, token(t), None, None))
        t = at(10, 9)
        self.assertIsNone(m.observe(t, token(t), None, None))
        t = at(10)
        self.assertEqual(m.observe(t, token(t), None, None), 'ack_missing')
        self.assertIsNone(m.observe(at(10, 11), token(t), None, None))
        self.assertEqual(m.observe(at(10, 12), token(t), token(t), at(10, 11)), 'clear')
        self.assertIsNone(m.observe(at(10, 13), token(t), token(t), at(10, 11)))
        self.assertIsNone(m.observe(at(11), token(at(11)), None, None))
        self.assertEqual(m.observe(at(12), None, None, None), 'frame_missing')

    def test_gap_night_and_backward_clock(self):
        m = DeliveryMonitor()
        t = at(16)
        self.assertEqual(m.observe(t, token(t), token(t), t), 'clear')
        self.assertIsNone(m.observe(at(17), None, None, None))
        self.assertIsNone(m.observe(at(19), None, None, None))  # skipped hour
        self.assertIsNone(m.observe(at(18), None, None, None))  # clock regressed
        self.assertIsNone(m.observe(at(20), None, None, None))
        self.assertIsNone(m.observe(at(6, day=27), None, None, None))
        self.assertEqual(m.observe(at(7, day=27), None, None, None), 'frame_missing')
        self.assertIsNone(m.observe(at(20, day=27), None, None, None))
        t = at(6, day=28)
        self.assertEqual(m.observe(t, token(t), token(t), t), 'clear')

    def test_reject_stale_or_invalid_ack(self):
        for reason in ('old_token', 'old_stamp', 'future_stamp', 'bad_frame', 'naive'):
            m = DeliveryMonitor()
            m.observe(at(8), None, None, None)
            for hour in (9, 10):
                t = at(hour)
                frame = ack = token(t)
                stamp = t
                if reason == 'old_token': ack = token(t-timedelta(hours=1))
                if reason == 'old_stamp': stamp = t-timedelta(hours=1)
                if reason == 'future_stamp': stamp = t+timedelta(hours=1)
                if reason == 'bad_frame': frame = ack = 'xxxxxxxxxxxx'+frame[12:]
                if reason == 'naive': stamp = t.replace(tzinfo=None)
                actual = m.observe(t, frame, ack, stamp)
                self.assertEqual(actual, None if hour == 9 else ('frame_missing' if reason=='bad_frame' else 'ack_missing'))


class BatteryTest(unittest.TestCase):
    def reading(self, m, hour, pct, minute=0):
        t = at(hour, minute)
        return m.observe(t, int(t.timestamp()), pct)

    def test_distinct_samples_and_hysteresis(self):
        m = BatteryMonitor()
        self.assertIsNone(self.reading(m, 8, 20))
        self.assertIsNone(self.reading(m, 8, 10, 30))
        self.assertEqual(self.reading(m, 9, 19), 'low')
        self.assertIsNone(self.reading(m, 10, 24))
        self.assertIsNone(self.reading(m, 11, None))
        self.assertEqual(self.reading(m, 12, 25), 'clear')
        self.assertIsNone(self.reading(m, 13, 100))

    def test_invalid_stale_gap_and_real_zero(self):
        m = BatteryMonitor()
        self.assertIsNone(self.reading(m, 8, 0))
        self.assertIsNone(self.reading(m, 9, float('nan')))
        self.assertIsNone(self.reading(m, 10, 0))
        self.assertIsNone(self.reading(m, 12, 0))
        self.assertIsNone(m.observe(at(13), int(at(9).timestamp()), 100))
        self.assertIsNone(m.observe(at(13), int(at(14).timestamp()), 0))
        self.assertEqual(self.reading(m, 13, 0), 'low')
        self.assertIsNone(self.reading(m, 14, 0))
        self.assertEqual(self.reading(m, 15, 26), 'clear')


if __name__ == '__main__':
    unittest.main()
