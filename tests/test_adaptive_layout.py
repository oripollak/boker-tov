from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from PIL import ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / 'tools'))
from render_preview import COMPONENT, layout_scenarios, preferred_renderer
from layout import BATTERY_BOX, CLOCK_WINDOW, SIZE


class AdaptiveLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.renderer = preferred_renderer(COMPONENT / 'fonts')
        cls.scenarios = {label: (now, payload) for label, now, payload in layout_scenarios()}

    def test_joint_width_allocation_and_local_type(self):
        r = self.renderer
        for label in ('sparse', 'one-heavy-day', 'balanced-heavy'):
            now, payload = self.scenarios[label]
            with patch.object(r, 'school_day', wraps=r.school_day) as days, patch.object(r, 'text', wraps=r.text) as text:
                frame = r.render(payload, now)
            self.assertEqual(frame.size, SIZE)
            tables = [call.args[2:6] for call in days.call_args_list]
            self.assertEqual(len(tables), 4)
            occupied = [set(range(right - width, right)) for right, width, _, _ in tables]
            for n, (right, width, top, bottom) in enumerate(tables):
                self.assertGreaterEqual(width, 94)
                self.assertTrue(234 <= right - width < right <= 780)
                self.assertTrue(52 < top < bottom < 389)
                self.assertTrue(all(not (occupied[n] & other) for other in occupied[:n]))
            _, widths, *_ = zip(*tables)
            if label == 'one-heavy-day':
                self.assertGreater(widths[0], widths[1])
                self.assertGreater(sum(widths[:2]), sum(widths[2:]))
                rows = [call.args for call in text.call_args_list if len(call.args) > 5 and 'שיעורים' in call.args[1]]
                self.assertIn(14, [row[5] for row in rows])
                self.assertIn(17, [row[5] for row in rows])
                self.assertTrue(any('עוד' in row[1] for row in rows))
            else:
                self.assertLessEqual(abs(sum(widths[:2]) - sum(widths[2:])), 4)

    def test_battery_and_calendar_share_corner_without_overlap(self):
        r = self.renderer
        for label in ('calendar-memorial', 'calendar-hanukkah', 'calendar-omer', 'sparse'):
            now, payload = self.scenarios[label]
            with patch.object(r, 'battery') as battery:
                under = r.render(payload, now)
            battery.assert_called_once()
            over = r.render(payload, now)
            self.assertIsNone(ImageChops.invert(under.crop(BATTERY_BOX).convert('L')).getbbox())
            difference = ImageChops.difference(under.convert('L'), over.convert('L')).getbbox()
            self.assertIsNotNone(difference)
            self.assertTrue(all(a <= b for a, b in zip(BATTERY_BOX[:2], difference[:2])))
            self.assertTrue(all(a >= b for a, b in zip(BATTERY_BOX[2:], difference[2:])))
            self.assertEqual(over.crop(CLOCK_WINDOW).tobytes(), under.crop(CLOCK_WINDOW).tobytes())
        draw = ImageDraw.Draw(over.convert('L'))
        self.assertLessEqual(r.measured_width(draw, '100%', 13, bold=True, ltr=True),
                             BATTERY_BOX[2] - BATTERY_BOX[0] - 30)

    def test_younger_notes_leave_weather_unchanged(self):
        r = self.renderer
        now, payload = self.scenarios['younger-notes']
        crop = (0, 0, 217, 318)
        baseline = r.render(dict(payload, younger=[]), now).crop(crop)
        self.assertEqual(baseline.tobytes(), r.render(payload, now).crop(crop).tobytes())

    def test_footer_prioritizes_calendar_when_overfull(self):
        r = self.renderer
        now, original = self.scenarios['calendar-omer']
        payload = dict(original, calendar=dict(original['calendar'],
                       events=['הודעת לוח ארוכה במיוחד עבור קבוצה גדולה של משתתפים'] * 50))
        with patch.object(r, 'battery') as battery, patch.object(r, 'text', wraps=r.text) as text:
            r.render(payload, now)
        battery.assert_not_called()
        footer = [call.args[1] for call in text.call_args_list if call.args[3] >= 394]
        self.assertTrue(any('19:27' in value for value in footer))
        self.assertTrue(any('שבועות' in value for value in footer))
        self.assertTrue(any('עוד פרטי לוח…' in value for value in footer))

    def test_joke_and_fact_keep_baselines(self):
        r = self.renderer
        now, payload = self.scenarios['sparse']
        without_battery = {k: v for k, v in payload.items() if k != 'battery_percent'}
        for candidate in (payload, without_battery):
            with patch.object(r, 'text', wraps=r.text) as text:
                r.render(candidate, now)
            footer = {call.args[1].split(' · ', 1)[0]: call.args[3] for call in text.call_args_list
                      if call.args[1].startswith(('עובדת היום', 'בדיחת היום'))}
            self.assertEqual(footer, {'עובדת היום': 398, 'בדיחת היום': 451})
