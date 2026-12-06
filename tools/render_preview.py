"""Render synthetic, non-private 800x480 preview images; never contacts HA."""
from datetime import datetime, timedelta
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components' / 'trmnl_family_screen'
sys.path.append(str(COMPONENT))
from layout import preferred_renderer, ISRAEL, shabbat_display_bounds
from content import COMBINED_PORTIONS, FACTS, JOKES, PORTIONS, portion_extended, portion_summary
from calendar_layer import calendar_payload
from pyluach import parshios
from hybrid import render_night
from pyluach.dates import GregorianDate


def demo_payload(now):
    def student(name, subjects, gifted=False):
        lessons = [{'period': i+1, 'name': name, 'source': 'מחוננים' if gifted and i < 3 else 'בית ספר'} for i, name in enumerate(subjects)]
        return {'name': name, 'lessons': lessons if now.weekday()!=5 else [],
                'events': [{'name': 'טיול כיתתי', 'date': '2026-12-06'}],
                'tomorrow': {'date': (now.date()+timedelta(days=1)).isoformat(),
                             'lessons': list(reversed(lessons)) if now.weekday()!=4 else [], 'events': []}}
    today, tomorrow = now.date().isoformat(), (now.date()+timedelta(days=1)).isoformat()
    agenda = {name: {today: {'status':'ok','events':[{'title':'חוג שחייה','time':'16:30–17:15'}]},
                     tomorrow: {'status':'ok','events':[{'title':'יום הולדת','time':''}]}}
              for name in ('תלמיד א׳','תלמיד ב׳','ילדה','ילד')}
    saturday = now.date() + timedelta(days=(5-now.weekday()) % 7)
    name = parshios.getparsha_string(GregorianDate.from_pydate(saturday), israel=True, hebrew=True)
    cal = calendar_payload(now)
    return {'calendar': cal, 'personal_agenda': agenda, 'children': [student('תלמיד א׳', ['מתמטיקה','מדעים','אנגלית','עברית','ספורט','תורה'], now.weekday()==3), student('תלמיד ב׳', ['עברית','חשבון','מוזיקה','אומנות','ספורט','אנגלית'])],
            'younger': [{'name':'ילדה','place':'גן הילדים','icon':'butterfly'}, {'name':'ילד','place':'מעון','icon':'bear'}],
            'notes': {'תלמיד א׳':'מחר להביא בקבוק מים'}, 'forecasts': [{'datetime':now.replace(hour=12).isoformat(),'condition':'partlycloudy','temperature':23,'templow':13,'precipitation_probability':20}, {'datetime':(now.replace(hour=12)+timedelta(days=1)).isoformat(),'condition':'rainy','temperature':20,'templow':11,'precipitation':4}],
            'hebrew_date':cal['hebrew_date'],
            'fact': FACTS[now.date().toordinal()%len(FACTS)], 'joke': JOKES[now.date().toordinal()%len(JOKES)],
            'portion': {'name':name, 'summary':portion_summary(name) if name else ''}}


def layout_scenarios():
    """Synthetic comparisons that exercise the independently allocated regions."""
    now = datetime(2026, 11, 25, 8, 17, tzinfo=ISRAEL)
    today, tomorrow = (now + timedelta(days=offset) for offset in (0, 1))
    long_title = 'פעילות מדעים משותפת: מחזור 2026 ותצפית על מערכות אקולוגיות'
    lessons = [{'period': i, 'name': long_title} for i in range(1, 19)]
    meetings = [{'title': f'{i} · {long_title}', 'time': '16:30–17:15'} for i in range(1, 12)]
    notices = [{'name': long_title, 'date': '2026-12-06'}] * 7
    for name, percent in [('sparse', 72), ('one-heavy-day', 100), ('balanced-heavy', 0), ('younger-notes', None)]:
        payload = demo_payload(now)
        payload['battery_percent'] = percent
        if name == 'sparse':
            payload['personal_agenda'] = {}
            payload['notes'] = {}
        for child in payload['children']:
            child['lessons'] = []
            child['tomorrow']['lessons'] = []
            child['events'] = []
        if name in ('one-heavy-day', 'balanced-heavy'):
            for child in payload['children'][:1 if name == 'one-heavy-day' else 2]:
                child.update(lessons=lessons, events=notices)
                agenda = payload['personal_agenda'][child['name']]
                agenda[today.date().isoformat()] = {'status': 'stale', 'events': meetings}
                if name == 'balanced-heavy':
                    child['tomorrow']['lessons'] = lessons
                    agenda[tomorrow.date().isoformat()] = {'status': 'ok', 'events': meetings}
                payload['notes'][child['name']] = long_title
        if name == 'younger-notes':
            for child in payload['younger']:
                payload['notes'][child['name']] = long_title
                payload['personal_agenda'][child['name']][today.date().isoformat()] = {'status': 'stale', 'events': meetings}
        yield name, now, payload
    unavailable = demo_payload(now)
    unavailable.update(forecasts=[], notes={}, personal_agenda={})
    unavailable["children"] = [{"name": student["name"], "incomplete": True}
                               for student in unavailable["children"]]
    yield "unavailable", now, unavailable
    shabbat = datetime(2026, 11, 28, 11, tzinfo=ISRAEL)
    payload = demo_payload(shabbat)
    longest = max((*PORTIONS, *COMBINED_PORTIONS), key=lambda name: sum(map(len, portion_extended(name))))
    payload.update(portion={'name': longest}, shabbat_mode=True, battery_percent=100)
    yield 'long-shabbat', shabbat, payload
    for icon in ('memorial', 'hanukkah', 'omer'):
        payload = demo_payload(now)
        payload['battery_percent'] = None
        event = {'memorial': 'ערב יום הזיכרון והתכנסות יישובית',
                 'hanukkah': 'חנוכה · נר שמיני', 'omer': 'ספירת העומר'}[icon]
        payload['calendar'] = {'icon': icon, 'candles': 8, 'events': [event],
                               'times': ['19:27 צאת הכוכבים', '20:10 סיום הטקס'],
                               'memorial': icon == 'memorial',
                               'omer': 'היום עשרים ושלושה ימים, שהם שלושה שבועות ושני ימים לעומר' if icon == 'omer' else ''}
        yield f'calendar-{icon}', now, payload


def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('output', type=Path); args=ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    fonts=COMPONENT/'fonts'; renderer=preferred_renderer(fonts)
    for label,day,hour in [('weekday',25,8),('thursday',26,8),('friday',27,11),('friday-evening',27,17),('shabbat',28,11),('motzei-shabbat',28,18)]:
        now=datetime(2026,11,day,hour,17,tzinfo=ISRAEL)
        payload = demo_payload(now)
        payload['battery_percent'] = 72
        renderer.render(payload, now).save(args.output/(label+'.png'))
    start,end = shabbat_display_bounds(datetime(2026,11,28,tzinfo=ISRAEL).date())
    for label, now in [('before-shabbat',start-timedelta(minutes=1)),('shabbat-entry',start),
                       ('before-shabbat-exit',end-timedelta(minutes=1)),('shabbat-exit',end)]:
        payload=demo_payload(now)
        payload['battery_percent']=72
        renderer.render(payload,now).save(args.output/(label+'.png'))
    now=datetime(2026,11,25,8,17,tzinfo=ISRAEL)
    for label, percent in [('battery-full',100),('battery-normal',72),('battery-low',5),('battery-unknown',None)]:
        payload=demo_payload(now)
        payload['battery_percent']=percent
        renderer.render(payload,now).save(args.output/(label+'.png'))
    for label, now, payload in layout_scenarios():
        renderer.render(payload, now).save(args.output/(label+'.png'))
    render_night(renderer).save(args.output/'night.png')

if __name__=='__main__': main()
