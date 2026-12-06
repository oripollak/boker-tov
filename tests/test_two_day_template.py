"""Render the sanitized example with synthetic HA state; no HA connection."""
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    import jinja2
    import yaml
except ImportError:
    jinja2 = yaml = None


@unittest.skipUnless(jinja2 and yaml, 'Jinja2 and PyYAML needed for example template test')
class TemplateTest(unittest.TestCase):
    def render(self, now, holiday_status='ok', holidays=(), complete=True):
        source = Path(__file__).resolve().parents[1] / 'examples' / 'children-mashov-package.yaml'
        frame = yaml.safe_load(source.read_text(encoding='utf-8'))['template'][0]['sensor'][0]['attributes']['frame']
        week = [{'day': n, 'lessons': [{'lesson': 1, 'subject': f'day {n}'}]} for n in range(1, 7)]
        timetable = {'weekly_schedule': week, 'source_status': 'ok', 'data_stale': False, 'weekly_schedule_complete': complete}
        holiday_attrs = {'items': list(holidays), 'source_status': holiday_status, 'data_stale': False}
        def attr(entity, key):
            if entity.endswith('_holidays_count'):
                return (holiday_attrs if 'school_' in entity else {'items': [], 'source_status': 'ok'}).get(key)
            return timetable.get(key)
        env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        env.filters['to_json'] = json.dumps
        value = env.from_string(frame).render(now=lambda: now, timedelta=timedelta, state_attr=attr,
                    states=lambda entity: '', device_id=lambda entity: None, device_entities=lambda device: [])
        self.assertTrue(value.startswith('v1|'))
        return json.loads(value[3:])

    def test_weekday_separate_days(self):
        data = self.render(datetime(2026,11,25,8,tzinfo=ZoneInfo('Asia/Jerusalem')))
        self.assertEqual(data['date'], '2026-11-25')
        regular = data['children'][1]
        self.assertEqual(regular['lessons'][0]['name'], 'day 4')
        self.assertEqual(regular['tomorrow']['date'], '2026-11-26')
        self.assertEqual(regular['tomorrow']['lessons'][0]['name'], 'day 5')

    def test_holiday_only_applies_to_correct_day_and_school(self):
        now = datetime(2026,11,25,8,tzinfo=ZoneInfo('Asia/Jerusalem'))
        holiday = {'start': '2026-11-26', 'end': '2026-11-26', 'name': 'holiday'}
        data = self.render(now, holidays=[holiday])
        self.assertEqual(len(data['children'][1]['lessons']), 1)
        self.assertEqual(data['children'][1]['tomorrow']['lessons'], [])
        self.assertEqual(len(data['children'][0]['tomorrow']['lessons']), 1)
        self.assertEqual(data['children'][0]['tomorrow']['lessons'][0]['source'], 'מחוננים')
        self.assertFalse(data['children'][1]['tomorrow']['events'][0]['stale'])
        stale = self.render(now, holiday_status='error', holidays=[holiday])
        self.assertEqual(len(stale['children'][1]['tomorrow']['lessons']), 1)
        self.assertTrue(stale['children'][1]['tomorrow']['events'][0]['stale'])

    def test_friday_saturday_sunday_and_incomplete(self):
        zone = ZoneInfo('Asia/Jerusalem')
        friday = self.render(datetime(2026,11,27,8,tzinfo=zone))['children'][1]
        self.assertEqual(friday['lessons'][0]['name'], 'day 6')
        self.assertEqual(friday['tomorrow']['date'], '2026-11-28')
        self.assertEqual(friday['tomorrow']['lessons'], [])
        saturday = self.render(datetime(2026,11,28,8,tzinfo=zone), complete=False)['children'][1]
        self.assertEqual(saturday['lessons'], [])
        self.assertEqual(saturday['tomorrow']['lessons'][0]['name'], 'day 1')
        self.assertTrue(saturday['tomorrow']['incomplete'])


if __name__ == '__main__': unittest.main()
