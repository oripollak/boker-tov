"""V5 calendar and layout regressions. No network, credentials or live family data."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

COMPONENT = Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'
sys.path.append(str(COMPONENT))
from personal_agenda import ISRAEL, PersonalCalendarCache, day_data, day_heading, events_on, midnight, normalize_events
from layout import FamilyScreen, preferred_renderer
from hybrid import render_night

DAY = date(2026, 11, 25)
NEXT = DAY + timedelta(days=1)


def event(title, start, end, **kw):
    return dict(summary=title, start=start, end=end, **kw)


class AgendaTest(unittest.TestCase):
    def test_headings_and_week_wrap(self):
        self.assertEqual(day_heading(DAY, 0), 'היום (ד׳)')
        self.assertEqual(day_heading(NEXT, 1), 'מחר (ה׳)')
        self.assertEqual(day_heading(date(2026, 11, 28), 0), 'היום (ש׳)')
        self.assertEqual(day_heading(date(2026, 11, 29), 1), 'מחר (א׳)')

    def test_all_day_exclusive_end_and_multiday(self):
        items = normalize_events([event('holiday', '2026-11-24', '2026-11-26')])
        self.assertEqual(events_on(items, DAY), [{'title': 'holiday', 'time': ''}])
        self.assertEqual(events_on(items, NEXT), [])

    def test_timezone_conversion_and_order(self):
        items = normalize_events([
            event('later', '2026-11-25T18:00:00+02:00', '2026-11-25T19:00:00+02:00'),
            event('earlier', '2026-11-25T14:30:00Z', '2026-11-25T15:15:00Z'),
            event('whole day', '2026-11-25', '2026-11-26'),
        ])
        self.assertEqual(events_on(items, DAY), [
            {'title': 'whole day', 'time': ''}, {'title': 'earlier', 'time': '16:30–17:15'},
            {'title': 'later', 'time': '18:00–19:00'}])

    def test_cross_midnight_and_exact_boundary(self):
        items = normalize_events([
            event('overnight', '2026-11-25T23:30:00+02:00', '2026-11-26T01:15:00+02:00'),
            event('ends midnight', '2026-11-25T22:30:00+02:00', '2026-11-26T00:00:00+02:00'),
        ])
        self.assertEqual([e['time'] for e in events_on(items, DAY)], ['22:30–24:00', '23:30–24:00'])
        self.assertEqual(events_on(items, NEXT), [{'title': 'overnight', 'time': '00:00–01:15'}])

    def test_duplicate_cancelled_and_recurring(self):
        recurring = event('repeat', '2026-11-25', '2026-11-26')
        items = normalize_events([recurring, recurring, event('repeat', '2026-11-26', '2026-11-27'),
                                  {'summary': 'cancelled', 'status': 'cancelled'}])
        self.assertEqual(len(items), 2)
        self.assertEqual(len(events_on(items, DAY)), 1)
        self.assertEqual(len(events_on(items, NEXT)), 1)

    def test_malformed_not_empty(self):
        for raw in (None, {}, [event('bad', '2026-11-26', '2026-11-25')],
                    [event('mixed', '2026-11-25', '2026-11-25T14:00:00+02:00')]):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                normalize_events(raw)

    def test_dst_window(self):
        for day, hours in ((date(2026, 3, 27), 23), (date(2026, 10, 25), 25)):
            self.assertEqual(midnight(day+timedelta(days=1)).timestamp()-midnight(day).timestamp(), hours*3600)

    def test_cache_cadence_failure_and_midnight(self):
        c = PersonalCalendarCache(30)
        start = datetime(2026, 11, 25, 23, 45, tzinfo=ISRAEL)
        mapping = {'A': 'calendar.a', 'B': 'calendar.b', 'C': 'calendar.c'}
        entities = list(mapping.values())
        self.assertEqual(c.due_entities(start, entities), entities)
        a, b = c.begin(start, entities)
        self.assertEqual((a, b), (DAY, DAY+timedelta(days=2)))
        c.success('calendar.a', a, b, [event('saved', '2026-11-26', '2026-11-27')])
        c.success('calendar.b', a, b, [])
        self.assertEqual(c.due_entities(start+timedelta(minutes=10), entities), [])
        self.assertEqual(c.due_entities(start+timedelta(minutes=15), entities), entities)
        c.begin(start+timedelta(minutes=15), entities)
        c.failure('calendar.a', 'timeout')
        snapshot = c.snapshot(mapping, NEXT)
        self.assertEqual(snapshot['A'][NEXT.isoformat()], {'status':'stale', 'events':[{'title':'saved','time':''}]})
        self.assertEqual(snapshot['B'][NEXT.isoformat()], {'status':'ok','events':[]})
        self.assertEqual(snapshot['A'][(NEXT+timedelta(days=1)).isoformat()]['status'], 'unavailable')
        self.assertEqual(snapshot['C'][NEXT.isoformat()]['status'], 'unavailable')
        self.assertEqual(c.due_entities(start+timedelta(minutes=44), entities), ['calendar.a'])
        self.assertEqual(c.due_entities(start+timedelta(minutes=45), entities), entities)
        c.success('calendar.a', NEXT, NEXT+timedelta(days=2), [])
        self.assertEqual(c.snapshot(mapping, NEXT)['A'][NEXT.isoformat()], {'status':'ok','events':[]})

    def test_key1_refresh_respects_provider_failure_backoff(self):
        cache = PersonalCalendarCache(30)
        start = datetime(2026, 11, 25, 10, tzinfo=ISRAEL)
        entities = ("calendar.a", "calendar.b")
        first, last = cache.begin(start, entities)
        cache.success("calendar.a", first, last, [])
        cache.failure("calendar.b", "timeout")
        self.assertEqual(cache.due_entities(start, entities), [])
        self.assertEqual(cache.due_entities(start, entities, manual=True), ["calendar.a"])
        self.assertEqual(cache.due_entities(start + timedelta(minutes=1), entities, manual=True), list(entities))

    def test_startup_retries_only_failed_calendars_before_hourly_frame(self):
        cache = PersonalCalendarCache(30)
        startup = datetime(2026, 11, 26, 11, 56, 2, tzinfo=ISRAEL)
        entities = ('calendar.a', 'calendar.b')
        first, last = cache.begin(startup, cache.due_entities(startup, entities))
        self.assertTrue(cache.failure('calendar.a', 'entity_missing'))
        cache.success('calendar.b', first, last, [])
        self.assertEqual(cache.due_entities(startup+timedelta(seconds=59), entities), [])
        retry = startup+timedelta(minutes=1)
        due = cache.due_entities(retry, entities)
        self.assertEqual(due, ['calendar.a'])
        cache.begin(retry, due)
        self.assertFalse(cache.failure('calendar.a', 'entity_missing'))
        self.assertEqual(cache.due_entities(retry+timedelta(seconds=119), entities), [])
        due = cache.due_entities(retry+timedelta(minutes=2), entities)
        self.assertEqual(due, ['calendar.a'])
        first, last = cache.begin(retry+timedelta(minutes=2), due)
        cache.success('calendar.a', first, last, [])
        self.assertEqual(cache.due_entities(startup.replace(hour=12, minute=0), entities), [])
        self.assertEqual(cache.snapshot({'A': 'calendar.a'}, first)['A'][first.isoformat()]['status'], 'ok')

    def test_private_cache_round_trip_preserves_only_usable_windows(self):
        cache = PersonalCalendarCache()
        last = DAY+timedelta(days=2)
        cache.success('calendar.a', DAY, last, [
            event('saved', '2026-11-26', '2026-11-27', description='do not store'),
            event('late', '2026-11-25T22:00:00Z', '2026-11-25T23:00:00Z'),
        ])
        cache.success('calendar.b', DAY, last, [])
        cache.success('calendar.unmapped', DAY, last, [])
        encoded = json.dumps(cache.dump())
        self.assertNotIn('do not store', encoded)
        data = json.loads(encoded)
        data['calendar.broken'] = {'first': 'invalid'}
        restored = PersonalCalendarCache()
        entities = ('calendar.a', 'calendar.b', 'calendar.broken')
        self.assertTrue(restored.restore(data, entities, NEXT))
        self.assertEqual(set(restored.dump()), {'calendar.a', 'calendar.b'})
        now = midnight(NEXT)+timedelta(minutes=5)
        self.assertEqual(restored.due_entities(now, entities), list(entities))
        result = restored.snapshot({'A': 'calendar.a', 'B': 'calendar.b'}, NEXT)
        self.assertEqual(result['A'][NEXT.isoformat()]['status'], 'stale')
        self.assertEqual(result['A'][NEXT.isoformat()]['events'], [
            {'title': 'saved', 'time': ''}, {'title': 'late', 'time': '00:00–01:00'},
        ])
        self.assertEqual(result['B'][NEXT.isoformat()], {'status': 'stale', 'events': []})
        self.assertEqual(result['A'][last.isoformat()]['status'], 'unavailable')
        self.assertTrue(restored.discard_expired(last))
        self.assertEqual(restored.dump(), {})

    def test_tomorrow_requires_exact_date(self):
        child = {'lessons': [{'name': 'today'}], 'tomorrow': {'date': NEXT.isoformat(), 'lessons': [{'name': 'next'}]}}
        self.assertEqual(day_data(child, DAY, DAY)['lessons'][0]['name'], 'today')
        self.assertEqual(day_data(child, NEXT, DAY)['lessons'][0]['name'], 'next')
        self.assertTrue(day_data(child, NEXT+timedelta(days=1), NEXT)['incomplete'])


class V5LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = COMPONENT / 'fonts'
        cls.legacy = FamilyScreen(f/'NotoSansHebrew-Regular.ttf', f/'NotoSansHebrew-Bold.ttf')

    def test_rubik_font_and_legacy_assets(self):
        f = COMPONENT / 'fonts'
        self.assertTrue((f/'Rubik.ttf').exists(), 'Bundled Rubik font missing')
        renderer = preferred_renderer(f)
        self.assertIn('Rubik', renderer.font(14).getname()[0])
        self.assertIn('Rubik', renderer.font(14, True).getname()[0])
        at = datetime(2026,11,25,12,7,tzinfo=ISRAEL)
        old = Image.new('L',(217,148),255)
        new = old.copy()
        self.legacy.clock_face(ImageDraw.Draw(old), at)
        renderer.clock_face(ImageDraw.Draw(new), at)
        self.assertEqual(old.tobytes(), new.tobytes())
        self.assertEqual(render_night(self.legacy).tobytes(), render_night(renderer).tobytes())

    def test_school_rows_and_timed_pair(self):
        class RecordingRenderer(FamilyScreen):
            def __init__(self):
                super().__init__(COMPONENT/'fonts'/'Rubik.ttf', COMPONENT/'fonts'/'Rubik.ttf', variable=True)
                self.calls = []
            def text(self, draw, value, x, y, width, size, **kwargs):
                self.calls.append((value,x,y,size,kwargs))
        r = RecordingRenderer()
        draw = ImageDraw.Draw(Image.new('L', (800, 480)))
        r.school_day(draw, {'lessons':[{'period':1,'name':'חשבון'}]}, 780,117,67,275,DAY,DAY,0,
                     {'status':'ok','events':[{'title':'יום הולדת','time':''},{'title':'חוג','time':'16:30–17:15'}]})
        self.assertEqual([x[0] for x in r.calls], ['היום (ד׳)','1 · חשבון','יום הולדת','חוג','16:30–17:15'])
        self.assertTrue(r.calls[-1][-1]['ltr'])
        self.assertTrue(all(y+size <= 275 for _,_,y,size,_ in r.calls))

    def test_day_view_overflow_stays_inside_column(self):
        class RecordingRenderer(FamilyScreen):
            def __init__(self):
                super().__init__(COMPONENT/'fonts'/'Rubik.ttf', COMPONENT/'fonts'/'Rubik.ttf', variable=True)
                self.calls = []
            def text(self, draw, value, x, y, width, size, **kw): self.calls.append((value,y,size))
        r = RecordingRenderer()
        draw = ImageDraw.Draw(Image.new('L', (800, 480)))
        r.school_day(draw, {'lessons':[{'period':i,'name':'שיעור'} for i in range(1,15)]},
                     780,117,67,275,DAY,DAY,0, {'status':'stale','events':[{'title':'חוג','time':'16:00–17:00'}]*8})
        self.assertTrue(all(y+size<=275 for _,y,size in r.calls))
        self.assertTrue(any('עוד' in x for x,_,_ in r.calls))
        self.assertTrue(any('לא עדכני' in x for x,_,_ in r.calls))

if __name__ == '__main__': unittest.main()
