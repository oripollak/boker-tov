"""Read-only Kit B HA data adapter. The actual entity mappings remain local."""
from datetime import timedelta
from .parents_data import clean, number, market_row, boi_rates, home_state, light_summary, event_key
from .personal_agenda import events_on, day_data

def value(hass, entity):
    s=hass.states.get(entity) if entity else None
    return s if s is not None and s.state not in ("unknown","unavailable","") else None

def read_value(hass, entity, now, max_minutes=None):
    s=value(hass,entity)
    if s is not None and max_minutes is not None:
        stamp=getattr(s,"last_reported",None) or s.last_updated
        if not timedelta(0)<=now-stamp<=timedelta(minutes=max_minutes):
            return None
    return s

def parent_payload(screen, payload, now):
    hass, cfg=screen.hass, screen.parent_config
    sources=cfg.get("sources",{})
    payload["parents"]=cfg["names"]
    weather=value(hass,screen.settings.get("weather_entity"))
    if weather:
        payload["temperature"]=number(weather.attributes.get("temperature"))
        payload["condition"]=weather.state
    if not screen.forecast_at or now-screen.forecast_at>timedelta(hours=3):
        payload["forecasts"]=[]
    # A published JSON/history entity is deliberately a provider boundary.
    market={}
    for name,entity in cfg.get("market_entities",{}).items():
        state=value(hass,entity)
        if state:
            from .parents_data import yahoo_chart
            raw=state.attributes
            if "chart" in raw:
                row=yahoo_chart(raw,now)
            else:
                row=market_row(raw.get("history"),now,state.state,raw.get("previous_close"),raw.get("quote_at"))
            market[name]=row
    payload["markets"]=market
    fx=read_value(hass,sources.get("fx"),now,24*60)
    payload["fx"]=number(fx.state) if fx else None
    euro=read_value(hass,sources.get("fx_eur"),now,24*60)
    payload["fx_eur"]=number(euro.state) if euro else None
    official=value(hass,sources.get("fx_boi"))
    if "fx_boi" in sources:
        rates=boi_rates(official.attributes.get("exchangeRates"),now) if official else {}
        payload.update(fx=rates.get("USD"),fx_eur=rates.get("EUR"),fx_representative=True)
    home=[]
    for key,label in (("boiler_forecast","צפי דוד"),("boiler","דוד"),("robot","רובוט"),("climate","מיזוג"),("lights","תאורה"),("faults","תקלות")):
        s=value(hass,sources.get(key))
        if s:home.append(label+": "+(home_state(key,s.state) or "לא זמין"))
        elif key in sources:home.append(label+": לא זמין")
    if cfg.get("light_entities") and "lights" not in sources:
        states=[value(hass,e) for e in cfg["light_entities"]]
        home.append("תאורה: "+light_summary([s.state if s else None for s in states]))
    temps=[]
    for key,label,unit in (("temperature","בבית","°"),("humidity","לחות","%")):
        s=value(hass,sources.get(key))
        n=number(s.state) if s else None
        if n is not None:temps.append(f"{label} {n:g}{unit}")
    if temps:home.insert(2," · ".join(temps))
    payload["home_rows"]=home or ["מקורות הבית טרם הוגדרו"]
    family=[]
    travel=read_value(hass,sources.get("travel"),now,90)
    duration=number(travel.state) if travel else None
    if "travel" in sources:
        payload["travel_row"] = (f"זמן נסיעה: {round(duration)} דק׳"
                                 if duration is not None and 0 <= duration <= 600 else "זמן נסיעה: לא זמין")
    cal=payload.get("calendar",{})
    family.extend(cal.get("times",[])[:2])
    family.extend(cal.get("events",[])[:2])
    # Remove exact same-date/title duplicates with the parent agendas, not unrelated events.
    seen=set()
    for name,days in payload.get("personal_agenda",{}).items():
        if name not in cfg["names"]:continue
        for day,data in days.items():
            for event in data.get("events",[]):
                seen.add(event_key(day,event.get("title")))
    upcoming=[]
    for key,label in (("family_calendar","משפחה"),("birthdays_calendar","יום הולדת")):
        entity=cfg.get(key)
        if not entity:continue
        entry=screen.personal_cache.entries.get(entity)
        if not entry:
            family.append(label+": יומן לא זמין")
            continue
        for offset in range(7):
            day=now.date()+timedelta(days=offset)
            if not entry[0]<=day<entry[1]:continue
            for event in events_on(entry[2],day):
                title=clean(event.get("title"))
                identity=event_key(day.isoformat(),title)
                if title and identity not in seen:
                    seen.add(identity)
                    when="היום" if offset==0 else "מחר" if offset==1 else f"בעוד {offset} ימים"
                    prefix="יום הולדת: " if key=="birthdays_calendar" else ""
                    stale=" · ישן" if entity in screen.personal_cache.failures else ""
                    upcoming.append((offset,when+": "+prefix+title+stale))
    family.extend(text for _,text in sorted(upcoming,key=lambda row:row[0]))
    # Child events are read from A's existing cache, without copying full timetables.
    child=screen.children_screen
    child_agenda = child.personal_cache.snapshot(child.personal_mapping, now.date()) if child else {}
    for name,days in child_agenda.items():
        for offset in (0,1):
            day=now.date()+timedelta(days=offset)
            for event in days.get(day.isoformat(),{}).get("events",[]):
                title=clean(event.get("title"),70)
                identity=event_key(day.isoformat(),title)
                if title and identity not in seen:
                    seen.add(identity)
                    family.append(f"{name} · "+("מחר " if offset else "")+title)
    # Include exceptional school events, but never the full timetable.
    for child_data in payload.get("children",[]):
        name=clean(child_data.get("name"),30)
        for offset in (0,1):
            day=now.date()+timedelta(days=offset)
            data=day_data(child_data,day,now.date())
            for event in data.get("events",[]):
                title=clean(event.get("name"),70)
                start=event.get("date","")
                end=event.get("end") or start
                identity=event_key(day.isoformat(),title)
                if title and identity not in seen and (not start or start<=day.isoformat()<=end):
                    seen.add(identity)
                    family.append(f"{name} · "+("מחר " if offset else "")+title)
    payload["family_rows"]=list(dict.fromkeys(family))
    payload["shabbat_rows"]=[*cal.get("events",[]),*cal.get("times",[])]
    if payload.get("portion",{}).get("name"):
        payload["shabbat_rows"].insert(0,"פרשת "+payload["portion"]["name"])
    return payload
