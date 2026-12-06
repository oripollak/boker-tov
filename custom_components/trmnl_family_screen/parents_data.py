"""Pure sanitization and calculations for Kit B; no HA or network dependency."""
from datetime import date, datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Jerusalem")
MARKETS = ("INTC", "S&P 500", "Russell 2000", "Nasdaq")

def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None

def clean(value, limit=180):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]

def parse_time(raw):
    try:
        t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except (ValueError, TypeError):
        return None

def market_row(history, now, quote=None, previous=None, quote_at=None):
    """History: [ISO trading date, close] pairs; all closes on one consistent basis.
    Quote and previous close optional, same basis as history. Never fabricate returns."""
    by_day = {}
    today = now.astimezone(TZ).date()
    if isinstance(history, list):
        for item in history[-400:]:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                continue
            try:
                day = date.fromisoformat(str(item[0]))
            except ValueError:
                continue
            close = number(item[1])
            if close is not None and close > 0 and day <= today:
                by_day[day] = close
    rows = sorted(by_day.items())
    q, prev = number(quote), number(previous)
    ts = parse_time(quote_at)
    # Ignore a future timestamp or a quote older than historical close date.
    valid_quote = (q is not None and q > 0 and ts is not None and ts <= now
                   and (not rows or ts.astimezone(TZ).date() >= rows[-1][0]))
    if valid_quote:
        asof = ts.astimezone(TZ).date()
        last = q
        daily = (q/prev-1)*100 if prev is not None and prev > 0 else None
    elif rows:
        asof, last = rows[-1]
        daily = (last/rows[-2][1]-1)*100 if len(rows)>1 else None
    else:
        return {"daily": None, "monthly": None, "points": [], "date": None, "stale": True}
    cutoff = asof-timedelta(days=30)
    baseline = next((v for d,v in reversed(rows) if d <= cutoff and (cutoff-d).days <= 7), None)
    points = [v for d,v in rows if cutoff <= d <= asof]
    monthly = (last/baseline-1)*100 if baseline else None
    if valid_quote and (not rows or rows[-1][0] < asof):
        points.append(last)
    elif valid_quote and points:
        points[-1] = last
    return {"daily": daily, "monthly": monthly, "points": points,
            "date": asof.isoformat(), "stale": (today-asof).days > 4}

def daily_weather(forecasts, now):
    out = {}
    if isinstance(forecasts, list):
        for entry in forecasts:
            if not isinstance(entry, dict):
                continue
            timestamp = parse_time(entry.get("datetime"))
            if timestamp:
                out[timestamp.astimezone(TZ).date()] = entry
    return [out.get(now.astimezone(TZ).date()+timedelta(days=i), {}) for i in range(7)]

def headlines(items, now, max_age=timedelta(hours=24)):
    result = []
    if not isinstance(items, list):
        return []
    for item in items[:100]:
        if not isinstance(item, dict):
            continue
        title, source = clean(item.get("title")), clean(item.get("source"), 30)
        ts = parse_time(item.get("published"))
        if not title or not source or not ts or not timedelta(0) <= now-ts <= max_age:
            continue
        result.append({"title": title, "source": source, "published": ts.isoformat()})
    latest={}
    for item in sorted(result, key=lambda i:parse_time(i["published"]), reverse=True):
        latest.setdefault(item["title"],item)
    return list(latest.values())[:3]

def yahoo_chart(raw, now):
    """Parse the unofficial chart response, using close prices (not total returns).
    Previous close is the preceding trading session, not chartPreviousClose
    (which refers to the beginning of a multi-month range)."""
    try:
        chart=raw["chart"]
        result=chart["result"][0]
        meta=result["meta"]
        zone=ZoneInfo(meta.get("exchangeTimezoneName","America/New_York"))
        stamps=result["timestamp"]
        closes=result["indicators"]["quote"][0]["close"]
        if len(stamps)!=len(closes) or len(stamps)>400:
            raise ValueError("invalid chart")
        rows=[]
        for stamp,close in zip(stamps,closes):
            n=number(close)
            if n is not None and n>0:
                rows.append([datetime.fromtimestamp(stamp,zone).date().isoformat(),n])
        quote=number(meta.get("regularMarketPrice"))
        qt=datetime.fromtimestamp(meta["regularMarketTime"],zone)
        previous=next((v for d,v in reversed(sorted(rows)) if d<qt.date().isoformat()),None)
        return market_row(rows,now,quote,previous,qt.isoformat())
    except (KeyError,IndexError,TypeError,ValueError,OverflowError,OSError):
        return market_row([],now)

def validate_parent_identity(settings,cfg):
    """Reject ambiguous calendar and cross-device telemetry mappings before setup."""
    names=cfg["names"]
    if (len(names)!=2 or len(set(names))!=2 or any(not clean(n) or n in ("__family__","__birthdays__") for n in names)
            or not set(cfg["personal_calendars"]) <= set(names)):
        raise ValueError("Configure two distinct parent names and map calendars only to those names")
    calendars=list(cfg["personal_calendars"].values())
    if len(set(calendars)) != len(calendars) or any(not x.startswith("calendar.") for x in calendars):
        raise ValueError("Parent calendars must be distinct calendar entities")
    if cfg.get("family_calendar") and not cfg["family_calendar"].startswith("calendar."):
        raise ValueError("Family calendar must be a calendar entity")
    if cfg.get("birthdays_calendar") and not cfg["birthdays_calendar"].startswith("calendar."):
        raise ValueError("Birthdays calendar must be a calendar entity")
    if len(set(cfg.get("light_entities",[])))!=len(cfg.get("light_entities",[])):
        raise ValueError("Duplicate light entities")
    keys=("panel_ack_entity","runtime_config_ack_entity","battery_sample_entity")
    a_ids={settings.get(k) for k in keys}-{None}
    b_ids={cfg[k] for k in keys}
    if len(b_ids)!=3 or a_ids&b_ids or any(not x.startswith("sensor.") for x in b_ids):
        raise ValueError("Kit B ACK, runtime and battery entities must be distinct sensor entities")

def boi_rates(raw, now):
    """Official representative ILS per one USD/EUR; reject old/future or invalid quotes."""
    result={}
    if not isinstance(raw,list):
        return result
    for item in raw:
        if not isinstance(item,dict) or item.get("key") not in ("USD","EUR"):
            continue
        rate=number(item.get("currentExchangeRate"))
        unit=number(item.get("unit",1))
        stamp=parse_time(item.get("lastUpdate"))
        if rate is None or rate<=0 or unit!=1 or stamp is None or not timedelta(0)<=now-stamp<=timedelta(days=7):
            continue
        key=item["key"]
        if key not in result or stamp>result[key][1]:
            result[key]=(rate,stamp)
    return {key:value[0] for key,value in result.items()}

HOME_STATES={
    "boiler":{"on":"פועל","off":"כבוי"},
    "robot":{"cleaning":"מנקה","docked":"בתחנה","returning":"חוזר","paused":"מושהה","idle":"ממתין","error":"תקלה"},
    "climate":{"off":"כבוי","cool":"קירור","heat":"חימום","heat_cool":"אוטומטי","auto":"אוטומטי","dry":"ייבוש","fan_only":"אוורור"},
}

def home_state(key,raw):
    text=clean(raw,90)
    if not text or text in ("unknown","unavailable"):
        return None
    return HOME_STATES.get(key,{}).get(text,text)

def light_summary(states):
    valid=[s for s in states if s in ("on","off")]
    if not valid:
        return "לא זמין"
    count=valid.count("on")
    return f"{count} דולקות"+(f" · {len(states)-len(valid)} לא זמין" if len(valid)!=len(states) else "")

def event_key(day,title):
    return (day,clean(title).casefold())
