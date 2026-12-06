from datetime import datetime
from pathlib import Path
import sys
import unittest
COMPONENT = Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'
sys.path.append(str(COMPONENT))
from layout import ISRAEL, FamilyScreen
from hybrid import is_day, hourly_slot, seconds_to_morning, render_night, HourlyFrames

class HybridTest(unittest.TestCase):
    def test_boundaries(self):
        at=lambda h,m: datetime(2026,11,25,h,m,tzinfo=ISRAEL)
        self.assertFalse(is_day(at(5,59)))
        self.assertTrue(is_day(at(6,0)))
        self.assertTrue(is_day(at(19,59)))
        self.assertFalse(is_day(at(20,0)))
        self.assertEqual(seconds_to_morning(at(20,0)),36000)
        self.assertEqual(hourly_slot(at(6,0)),hourly_slot(at(6,59)))
        self.assertEqual(hourly_slot(at(7,0)),hourly_slot(at(6,0))+1)
    def test_dst_nights(self):
        self.assertEqual(seconds_to_morning(datetime(2026,3,26,20,0,tzinfo=ISRAEL)),9*3600)
        self.assertEqual(seconds_to_morning(datetime(2026,10,24,20,0,tzinfo=ISRAEL)),11*3600)
    def test_night_bitmap(self):
        f=COMPONENT/'fonts'; screen=FamilyScreen(f/'NotoSansHebrew-Regular.ttf',f/'NotoSansHebrew-Bold.ttf')
        image=render_night(screen)
        self.assertEqual(image.mode,'1'); self.assertEqual(image.size,(800,480)); self.assertEqual(len(image.tobytes()),48000)
    def test_hourly_transport_and_ack(self):
        f=COMPONENT/'fonts'; model=HourlyFrames(FamilyScreen(f/'NotoSansHebrew-Regular.ttf',f/'NotoSansHebrew-Bold.ttf'))
        at=lambda h,m: datetime(2026,11,25,h,m,tzinfo=ISRAEL)
        self.assertFalse(model.needs_content(at(5,59)))
        self.assertTrue(model.needs_content(at(6,0)))
        token,parts=model.update_content(at(6,0),{})
        self.assertEqual(len(parts),4)
        self.assertTrue(all(p.startswith(token+':') for p in parts.values()))
        self.assertFalse(model.needs_content(at(6,1)))
        self.assertEqual(model.projection(at(6,1))[1],'preview_unconfirmed')
        self.assertFalse(model.acknowledge('wrong',at(6,1)))
        self.assertTrue(model.acknowledge(token,at(6,1)))
        image,kind=model.projection(at(6,2))
        self.assertEqual(kind,'projected_from_last_ack')
        self.assertNotEqual(image.tobytes(),model.confirmed[2].tobytes())
        self.assertTrue(model.needs_content(at(7,0)))
        new,_=model.update_content(at(7,0),{})
        self.assertNotEqual(token,new)
        self.assertTrue(model.acknowledge(new,at(7,0)))
        self.assertFalse(model.acknowledge(token,at(7,1)))
        self.assertFalse(model.needs_content(at(20,0)))
        self.assertEqual(model.projection(at(20,0))[1],'scheduled_night_unconfirmed')

    def test_key1_salts_identical_pixels_without_changing_slot(self):
        fonts = COMPONENT / 'fonts'
        renderer = FamilyScreen(fonts/'NotoSansHebrew-Regular.ttf', fonts/'NotoSansHebrew-Bold.ttf')
        screen = HourlyFrames(renderer)
        other_screen = HourlyFrames(renderer)
        now = datetime(2026, 11, 25, 10, 15, tzinfo=ISRAEL)
        scheduled, _ = screen.update_content(now, {})
        other_screen.update_content(now, {})
        first, parts = screen.update_content(now, {}, 'a' * 32)
        second, _ = screen.update_content(now, {}, 'b' * 32)
        self.assertEqual(len({scheduled, first, second}), 3)
        self.assertEqual(first.split(':')[1], scheduled.split(':')[1])
        self.assertTrue(all(part.startswith(first + ':') for part in parts.values()))
        self.assertFalse(screen.needs_content(now))
        self.assertTrue(screen.acknowledge(second, now))
        self.assertEqual(other_screen.latest[0], scheduled)
        self.assertFalse(other_screen.acknowledge(second, now))

    def test_key1_night_preview_waits_for_ack_and_keeps_morning_due(self):
        fonts = COMPONENT / 'fonts'
        screen = HourlyFrames(FamilyScreen(fonts/'NotoSansHebrew-Regular.ttf', fonts/'NotoSansHebrew-Bold.ttf'))
        night = datetime(2026, 11, 25, 22, 15, tzinfo=ISRAEL)
        token, _ = screen.update_content(night, {}, 'c' * 32)
        self.assertIsNone(screen.slot)
        self.assertIsNone(screen.latest)
        self.assertEqual(screen.projection(night)[1], 'scheduled_night_unconfirmed')
        self.assertTrue(screen.acknowledge(token, night))
        self.assertEqual(screen.projection(night)[1], 'confirmed_manual_night')
        morning = datetime(2026, 11, 26, 6, tzinfo=ISRAEL)
        self.assertTrue(screen.needs_content(morning))
        self.assertIsNone(screen.confirmed_night_refresh(morning))

    def test_parents_keep_content_and_project_only_clock_after_hours(self):
        fonts = COMPONENT / 'fonts'
        screen = HourlyFrames(
            FamilyScreen(fonts/'NotoSansHebrew-Regular.ttf', fonts/'NotoSansHebrew-Bold.ttf'),
            clock_only_after_hours=True,
        )
        evening = datetime(2026, 11, 25, 21, 59, tzinfo=ISRAEL)
        night = datetime(2026, 11, 25, 22, tzinfo=ISRAEL)
        morning = datetime(2026, 11, 26, 6, tzinfo=ISRAEL)
        self.assertTrue(screen.accepts_key1(evening))
        frame, _ = screen.update_content(evening, {})
        self.assertTrue(screen.acknowledge(frame, evening))
        self.assertTrue(screen.accepts_key1(night))
        self.assertFalse(screen.scheduled_calendar_poll(night))
        self.assertFalse(screen.needs_content(night))
        projected, kind = screen.projection(night)
        self.assertEqual(kind, 'projected_from_last_ack')
        self.assertNotEqual(screen.confirmed[2].tobytes(), projected.tobytes())
        restored = HourlyFrames(screen.renderer, clock_only_after_hours=True)
        saved = screen.save_confirmed()
        restored.restore_confirmed(saved, night)
        self.assertEqual(restored.last_ack_at, evening)
        self.assertEqual(restored.projection(night)[0].tobytes(), projected.tobytes())
        invalid = HourlyFrames(screen.renderer, clock_only_after_hours=True)
        with self.assertRaises(ValueError):
            invalid.restore_confirmed(dict(saved, pixels="bad"), night)
        manual, _ = screen.update_content(night, {}, 'd' * 32)
        self.assertNotEqual(manual, frame)
        self.assertTrue(screen.acknowledge(manual, night))
        self.assertFalse(screen.needs_content(night))
        self.assertEqual(screen.projection(night)[1], 'projected_from_last_ack')
        self.assertTrue(screen.accepts_key1(morning))
        self.assertTrue(screen.needs_content(morning))

if __name__=='__main__': unittest.main()
