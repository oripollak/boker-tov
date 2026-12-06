"""Synthetic 800x480 previews for V4, no live HA/private data."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
import argparse
from render_preview import demo_payload, preferred_renderer, COMPONENT, ISRAEL
from calendar_layer import calendar_payload, civil, dates

CASES={
    'hanukkah_1559':(date(2026,12,10),time(15,59)),
    'hanukkah_1600':(date(2026,12,10),time(16)),
    'hanukkah_first':(date(2026,12,4),time(16)),
    'hanukkah_eighth':(date(2026,12,12),time(15)),
    'omer':(civil(dates.HebrewDate(5787,1,16))+timedelta(days=12),time(11)),
    'omer_memorial':(civil(dates.HebrewDate(5787,1,16))+timedelta(days=11),time(11)),
    'lag_baomer':(civil(dates.HebrewDate(5787,2,18)),time(11)),
    'fast':(date(2026,12,20),time(9)),
    'fast_eve':(date(2026,12,19),time(11)),
    'shabbat':(date(2026,11,28),time(11)),
    'rosh_hashana':(civil(dates.HebrewDate(5788,7,1)),time(11)),
    'yom_kippur':(civil(dates.HebrewDate(5787,7,10)),time(11)),
    'sukkot':(civil(dates.HebrewDate(5787,7,15)),time(11)),
    'simchat_torah':(civil(dates.HebrewDate(5787,7,22)),time(11)),
    'purim':(civil(dates.HebrewDate(5787,13,14)),time(11)),
    'pesach':(civil(dates.HebrewDate(5787,1,15)),time(11)),
    'shavuot':(civil(dates.HebrewDate(5787,3,6)),time(11)),
    'independence':(date(2027,5,12),time(11)),
    'memorial':(date(2027,5,11),time(11)),
    'shoah':(date(2027,5,4),time(11)),
    'rosh_chodesh':(civil(dates.HebrewDate(5787,11,1)),time(11)),
    'tu_bishvat':(civil(dates.HebrewDate(5787,11,15)),time(11)),
    'jerusalem':(civil(dates.HebrewDate(5787,2,28)),time(11)),
}

def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    fonts=COMPONENT/'fonts';renderer=preferred_renderer(fonts)
    from pyluach import parshios
    from content import portion_summary
    from layout import shabbat_view
    for name,(day,clock) in CASES.items():
        now=datetime.combine(day,clock,ISRAEL);payload=demo_payload(now)
        cal=calendar_payload(now);payload['calendar']=cal;payload['hebrew_date']=cal['hebrew_date']
        if shabbat_view(now):
            sat=day+timedelta(days=1 if day.weekday()==4 else 0)
            parsha=parshios.getparsha_string(dates.GregorianDate.from_pydate(sat),israel=True,hebrew=True)
            payload['portion']={'name':parsha,'summary':portion_summary(parsha) if parsha else ''}
        # Do not show fictional school lessons on Yom Tov in demo; real HA uses verified Mashov data.
        if cal['yom_tov']:
            for child in payload['children']: child['lessons']=[];child['events']=[]
        renderer.render(payload,now).save(a.output/(name+'.png'))
if __name__=='__main__': main()
