"""Offline Israel calendar and configurable local astronomical estimates.

No external requests, credentials, or HA imports. Civil observances use the
local Gregorian date; Jewish dates turn at sunset, Omer at configured tzeit.
Times are estimates until checked against the family's local calendar.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from math import acos, asin, cos, degrees, radians, sin, tan
from zoneinfo import ZoneInfo
from pyluach import dates, parshios

TZ = ZoneInfo('Asia/Jerusalem')
DAY = timedelta(days=1)

@dataclass(frozen=True)
class ZmanimConfig:
    latitude: float = 31.78
    longitude: float = 35.22
    candle_minutes: int = 20
    havdalah_angle: float = 8.5
    dawn_angle: float = 16.1
    minor_end_angle: float = 4.8
    tisha_end_angle: float = 7.083
    omer_angle: float = 6.2
    # Conventional sea-level unobstructed horizon; no unsupported elevation correction.
    sunset_angle: float = 0.833

    def __post_init__(self):
        if not (-60 <= self.latitude <= 60 and -180 <= self.longitude <= 180):
            raise ValueError('Invalid calendar coordinates')
        if not (1 <= self.candle_minutes <= 90):
            raise ValueError('Invalid candle offset')
        if not (0.5 <= self.sunset_angle <= 3 and 3 <= self.minor_end_angle <= self.tisha_end_angle <= self.havdalah_angle <= 20 and 3 <= self.omer_angle <= 20 and 10 <= self.dawn_angle <= 22):
            raise ValueError('Invalid solar angle configuration')

@lru_cache(maxsize=4096)
def solar(day, cfg, angle, rising=False):
    """NOAA/Meeus solar declination and equation of time, iterated at event UTC.
    Returns None if no crossing; not terrain-aware. Do not silently invent times.
    """
    midnight = datetime.combine(day, time(), timezone.utc)
    minutes = 720 - 4*cfg.longitude + (-360 if rising else 360)
    for _ in range(5):
        jd = (midnight.timestamp() + minutes*60)/86400 + 2440587.5
        t = (jd-2451545)/36525
        l = radians((280.46646+t*(36000.76983+t*.0003032))%360)
        m = radians(357.52911+t*(35999.05029-.0001537*t))
        e = .016708634-t*(.000042037+.0000001267*t)
        c = radians((1.914602-t*(.004817+.000014*t))*sin(m)+(.019993-.000101*t)*sin(2*m)+.000289*sin(3*m))
        omega = radians(125.04-1934.136*t)
        lam = l+c-radians(.00569+.00478*sin(omega))
        eps = radians(23+(26+(21.448-t*(46.815+t*(.00059-t*.001813)))/60)/60+.00256*cos(omega))
        dec = asin(sin(eps)*sin(lam))
        y = tan(eps/2)**2
        eq = 4*degrees(y*sin(2*l)-2*e*sin(m)+4*e*y*sin(m)*cos(2*l)-.5*y*y*sin(4*l)-1.25*e*e*sin(2*m))
        lat = radians(cfg.latitude)
        v = (sin(radians(-angle))-sin(lat)*sin(dec))/(cos(lat)*cos(dec))
        if not -1 <= v <= 1:
            return None
        minutes = 720-4*cfg.longitude-eq+(-1 if rising else 1)*4*degrees(acos(v))
    return (midnight+timedelta(minutes=minutes)).astimezone(TZ)


def stamp(dt, later=False):
    if dt is None:
        return 'לא זמין'
    if later and (dt.second or dt.microsecond):
        dt += timedelta(minutes=1)
    return dt.strftime('%H:%M')


def heb(day):
    return dates.GregorianDate.from_pydate(day).to_heb()


def civil(h):
    return h.to_greg().to_pydate()


def candle_count(h):
    n = int(h-dates.HebrewDate(h.year,9,25)) if h >= dates.HebrewDate(h.year,9,25) else -1
    # pyluach subtraction is absolute, guarded above.
    return n+1 if 0 <= n < 8 else 0


def chanukah(now, cfg=ZmanimConfig()):
    now = now.astimezone(TZ)
    d = now.date(); h = heb(d)
    sunset = solar(d,cfg,cfg.sunset_angle)
    if now.hour >= 16:
        current, upcoming = candle_count(h), candle_count(heb(d+DAY))
        if upcoming:
            return upcoming, f'הערב מדליקים {upcoming} נרות' if upcoming != 1 else 'הערב מדליקים נר אחד'
        if current == 8:
            return 0, 'חנוכה מסתיים הערב'
        return 0, ''
    current = candle_count(heb(d+DAY) if sunset and now >= sunset else h)
    if current:
        return current, f'חנוכה · נר {current}'
    if candle_count(heb(d+DAY)) == 1:
        return 0, 'הערב מתחיל חנוכה'
    return 0, ''

ONES = ['','אחד','שניים','שלושה','ארבעה','חמישה','שישה','שבעה','שמונה','תשעה']

def number(n):
    if n < 10: return ONES[n]
    if n == 10: return 'עשרה'
    if n < 20: return ('אחד' if n == 11 else 'שנים' if n == 12 else ONES[n-10])+' עשר'
    tens = {2:'עשרים',3:'שלושים',4:'ארבעים'}[n//10]
    return tens + (' ו'+ONES[n%10] if n%10 else '')

def omer_text(n):
    if not 1 <= n <= 49: return ''
    if n==1: return 'היום יום אחד לעומר'
    text = f'היום {"שני" if n==2 else number(n)} ימים לעומר'
    w,d=divmod(n,7)
    if w:
        text += ', שהם '+('שבוע אחד' if w==1 else 'שבועיים' if w==2 else number(w)+' שבועות')
        if d: text += ' ו'+('יום אחד' if d==1 else 'יומיים' if d==2 else number(d)+' ימים')
    return text


def omer_count(now,cfg=ZmanimConfig()):
    now=now.astimezone(TZ)
    d=now.date(); end=solar(d,cfg,cfg.omer_angle)
    if end and now>=end: d+=DAY
    h=heb(d); start=dates.HebrewDate(h.year,1,16)
    n=int(h-start)+1 if h>=start else 0
    return n if 1<=n<=49 else 0

# (short display name, icon, priority) – more urgent information first.
FESTIVALS={
    (7,1):('ראש השנה','shofar',3),(7,2):('ראש השנה','shofar',3),
    (7,10):('יום הכיפורים','book',1),(7,15):('סוכות','sukkah',3),
    (7,21):('הושענא רבה','lulav',6),(7,22):('שמחת תורה','scroll',3),
    (11,15):('ט״ו בשבט','tree',6),(1,15):('פסח','matzah',3),
    (1,21):('שביעי של פסח','matzah',3),(2,14):('פסח שני','matzah',6),
    (2,18):('ל״ג בעומר','bonfire',6),(3,6):('שבועות','book',3),(5,15):('ט״ו באב','heart',6),
    (8,29):('חג הסיגד','mountain',6),(8,7):('יום העלייה בבתי הספר','flag',6),
    (1,10):('יום העלייה','flag',6),(11,30):('יום המשפחה','family',6),
    (2,28):('יום ירושלים','walls',6),
}

def yom_tov(h):
    return (h.month,h.day) in {(7,1),(7,2),(7,10),(7,15),(7,22),(1,15),(1,21),(3,6)}

@lru_cache(maxsize=100)
def modern(year):
    # Current Israeli rules (not historical before the modern amendments).
    shoah=civil(dates.HebrewDate(year,1,27))
    if shoah.weekday()==4: shoah-=DAY
    elif shoah.weekday()==6: shoah+=DAY
    independence=civil(dates.HebrewDate(year,2,5))
    independence+=timedelta(days={4:-1,5:-2,0:1}.get(independence.weekday(),0))
    return {shoah:('יום השואה והגבורה','memorial',2),independence-DAY:('יום הזיכרון','memorial',2),independence:('יום העצמאות','flag',4)}


def fast_name(d):
    h=heb(d)
    if (h.month,h.day)==(7,10): return 'יום הכיפורים'
    name=h.fast_day(hebrew=True)
    if name: return 'צום '+name if name in ('י״ז בתמוז','ט׳ באב','י׳ בטבת') else name
    if h.month==1 and (h.day==14 and d.weekday()!=5 or h.day==12 and (d+2*DAY).weekday()==5):
        return 'תענית בכורות'
    return ''


def restricted(d): return d.weekday()==5 or yom_tov(heb(d))


def day_events(d):
    h=heb(d); key=h.month,h.day; items=[]
    if key in FESTIVALS: items.append(FESTIVALS[key])
    if h.month in (1,7) and 16<=h.day<= (20 if h.month==1 else 20):
        items.append(('חול המועד '+('פסח' if h.month==1 else 'סוכות'),'matzah' if h.month==1 else 'sukkah',6))
    # Determine leap year by validity of month 13 rather than translated names.
    try: dates.HebrewDate(h.year,13,1); adar=13
    except ValueError: adar=12
    if h.month==adar and h.day in (14,15): items.append(('פורים' if h.day==14 else 'שושן פורים','mask',4))
    if adar==13 and h.month==12 and h.day in (14,15): items.append(('פורים קטן' if h.day==14 else 'שושן פורים קטן','mask',6))
    if h.day==30 or (h.day==1 and h.month!=7):
        month=(heb(d+DAY) if h.day==30 else h).month_name(hebrew=True)
        items.append(('ראש חודש '+month,'moon',7))
    if h.month==adar and h.day==7: items.append(('יום זיכרון לחללים שמקום קבורתם לא נודע','memorial',2))
    if d in modern(h.year): items.append(modern(h.year)[d])
    if d.weekday()==5:
        items.append(('שבת שלום','shabbat',5))
        special=parshios.four_parshios(h,hebrew=True)
        if special: items.append(('שבת '+special,'scroll',6))
        if h.month==1 and 8<=h.day<=14: items.append(('שבת הגדול','scroll',6))
        if h.month==7 and 3<=h.day<=9: items.append(('שבת שובה','scroll',6))
        if h.month==5 and 10<=h.day<=16: items.append(('שבת נחמו','scroll',6))
    if yom_tov(heb(d+DAY)) and not yom_tov(h):
        items.append(('ערב '+FESTIVALS[(heb(d+DAY).month,heb(d+DAY).day)][0],'shabbat',6))
    if key in ((1,22),(3,7),(7,23)):
        items.append(('אסרו חג','scroll',6))
    name=fast_name(d)
    if name and name!='יום הכיפורים': items.append((name,'fast',1))
    return items


def range_lines(d,cfg):
    """Find upcoming/current contiguous Shabbat/Yom Tov window, not a false early exit."""
    # Show ordinary Shabbat only on civil Friday and Saturday. A contiguous
    # Yom Tov/Shabbat period still appears from the eve of its first holy day.
    candidate=next((d+i*DAY for i in range(2) if restricted(d+i*DAY)),None)
    if candidate is None: return []
    start=end=candidate
    while restricted(start-DAY): start-=DAY
    while restricted(end+DAY): end+=DAY
    entry=solar(start-DAY,cfg,cfg.sunset_angle)
    if entry: entry-=timedelta(minutes=cfg.candle_minutes)
    exit=solar(end,cfg,cfg.havdalah_angle)
    tag='שבת' if start==end and start.weekday()==5 else 'חג' if start==end else 'שבת וחג' if any((start+i*DAY).weekday()==5 for i in range((end-start).days+1)) else 'חג'
    def label(day): return ('א׳','ב׳','ג׳','ד׳','ה׳','ו׳','שבת')[(day.weekday()+1)%7]
    lines=[f'כניסת {tag} {label(start-DAY)} {stamp(entry)} · יציאה {label(end)} {stamp(exit,True)}']
    for i in range((end-start).days):
        dt=start+i*DAY
        if (dt+DAY).weekday()==5:
            crossing=solar(dt,cfg,cfg.sunset_angle)
            if crossing: crossing-=timedelta(minutes=cfg.candle_minutes)
            lines.append(f'מעבר לשבת {label(dt)} {stamp(crossing)}')
        else:
            lines.append(f'הדלקת חג אחרי {label(dt)} {stamp(solar(dt,cfg,cfg.havdalah_angle),True)}')
    return lines


def fast_lines(d,cfg):
    name=fast_name(d)
    if not name: return []
    h=heb(d); major=name in ('יום הכיפורים','צום ט׳ באב')
    start=solar(d-DAY,cfg,cfg.sunset_angle) if major else solar(d,cfg,cfg.dawn_angle,True)
    if name=='יום הכיפורים' and start: start-=timedelta(minutes=cfg.candle_minutes)
    end=solar(d,cfg,cfg.havdalah_angle if name=='יום הכיפורים' else cfg.tisha_end_angle if major else cfg.minor_end_angle)
    if name=='תענית בכורות': return [f'תענית בכורות: {stamp(start)}–{stamp(end,True)} (לפי המנהג)']
    return [f'{name}: '+('מאתמול ' if major else '')+f'{stamp(start)}–{stamp(end,True)}']


def calendar_payload(instant,cfg=ZmanimConfig(), *, verified_times=False):
    if instant.tzinfo is None: raise ValueError('aware time required')
    now=instant.astimezone(TZ); d=now.date(); sunset=solar(d,cfg,cfg.sunset_angle)
    hd=d+DAY if sunset and now>=sunset else d
    # National/school day remains civil; do not label next morning's memorial before sunset.
    events=day_events(hd) if hd==d else [e for e in day_events(hd) if e[1] not in ('memorial','flag','family')] + [e for e in day_events(d) if e[1] in ('memorial','flag','family')]
    # An upcoming fast that begins tonight is still relevant even before midnight.
    candles,han=chanukah(now,cfg)
    if han: events.append((han,'hanukkah',4))
    n=omer_count(now,cfg)
    if n==33 and not any(e[0]=='ל״ג בעומר' for e in events): events.append(('ל״ג בעומר','bonfire',6))
    events=sorted(set(events),key=lambda e:(e[2],e[0]))
    times=range_lines(d,cfg)
    if fast_name(d):
        times+=fast_lines(d,cfg)
    elif fast_name(d+DAY):
        future=fast_lines(d+DAY,cfg)
        times+=['מחר · '+s.replace('מאתמול ','מהערב ') for s in future]
        if not any(e[1]=='fast' or e[0]=='יום הכיפורים' for e in events):
            events.append(('מחר '+fast_name(d+DAY),'fast',6))
            events.sort(key=lambda e:(e[2],e[0]))
    # Keep both Shabbat and Yom Tov timing if a fast occurs, even at a shared boundary.

    if candles and now.hour>=16 and d.weekday()==4:
        times+=['נרות חנוכה לפני נרות שבת']
    if candles and now.hour>=16 and d.weekday()==5:
        times+=['נרות חנוכה אחרי צאת שבת '+stamp(solar(d,cfg,cfg.havdalah_angle),True)]
    memorial=any(e[1]=='memorial' for e in events)
    return {'events':[e[0] for e in events], 'icon':events[0][1] if events else ('shabbat' if times else 'omer' if n else ''),
            'candles':candles,'hanukkah':han,'omer':omer_text(n),'times':times,'memorial':memorial,
            'hebrew_date':heb(hd).hebrew_date_string(), 'yom_tov':yom_tov(heb(hd)),
            'verified_times':verified_times}
