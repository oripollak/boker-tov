"""Calendar response normalization, retry scheduling and date-aware cache."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ISRAEL = ZoneInfo("Asia/Jerusalem")
DAY_LETTERS = ("ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳", "א׳")
RETRY_SECONDS = (60, 120, 240, 300)


def day_heading(day, offset):
    return ("היום" if offset == 0 else "מחר") + f" ({DAY_LETTERS[day.weekday()]})"


def midnight(day):
    return datetime.combine(day, time.min, tzinfo=ISRAEL)


def day_data(child, day, today):
    """Never assign a different date's timetable to the requested day."""
    if day == today:
        return child
    tomorrow = child.get("tomorrow")
    if isinstance(tomorrow, dict) and tomorrow.get("date") == day.isoformat():
        return tomorrow
    return {"lessons": [], "incomplete": True, "events": []}


def upcoming_school_events(events, today):
    """Display-only deduplication; keep per-source closure data untouched."""
    latest = today + timedelta(days=7)
    unique = {}
    for event in events:
        if event.get("stale"):
            continue
        try:
            start = date.fromisoformat(event.get("date", ""))
            end = date.fromisoformat(event.get("end") or event["date"])
        except (KeyError, TypeError, ValueError):
            continue
        name = " ".join(event.get("name", "").split())
        if not name or end < start or end < today or start > latest:
            continue
        key = (start, name)
        if key not in unique:
            unique[key] = dict(event, name=name)
    return [unique[key] for key in sorted(unique)]


def _parse(value):
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, str):
        if len(value) == 10:
            return date.fromisoformat(value)
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("Invalid event boundary")
    if result.tzinfo is None:
        result = result.replace(tzinfo=ISRAEL)
    return result.astimezone(ISRAEL)


def normalize_events(events):
    """Keep only title and time data. Reject malformed responses, not as empty."""
    if not isinstance(events, list):
        raise ValueError("Calendar events must be a list")
    result = []
    seen = set()
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Invalid calendar event")
        if str(event.get("status", "")).lower() in ("cancelled", "canceled"):
            continue
        start, end = _parse(event.get("start")), _parse(event.get("end"))
        title = " ".join(str(event.get("summary") or "אירוע ללא שם").split())
        timed = isinstance(start, datetime)
        if timed != isinstance(end, datetime):
            raise ValueError("Mixed calendar boundary types")
        a, b = (start.timestamp(), end.timestamp()) if timed else (start, end)
        if b < a or (not timed and b == a):
            raise ValueError("Invalid event duration")
        key = (title, timed, a, b)
        if key not in seen:
            seen.add(key)
            result.append((title, start, end, timed))
    return result


def events_on(events, day):
    """All-day end is exclusive. Clip timed events at local day boundaries."""
    low, high = midnight(day), midnight(day + timedelta(days=1))
    lo, hi = low.timestamp(), high.timestamp()
    found = []
    for title, start, end, timed in events:
        if not timed:
            if start <= day < end:
                found.append((0, 0, title, {"title": title, "time": ""}))
            continue
        a, b = start.timestamp(), end.timestamp()
        if a >= hi or b < lo or (b == lo and a < lo):
            continue
        first = "00:00" if a < lo else start.strftime("%H:%M")
        last = "24:00" if b >= hi else end.strftime("%H:%M")
        found.append((1, max(a, lo), title, {"title": title, "time": f"{first}–{last}"}))
    return [entry[3] for entry in sorted(found, key=lambda entry: entry[:3])]


class PersonalCalendarCache:
    def __init__(self, minutes=30, horizon_days=2):
        if not 2 <= horizon_days <= 7:
            raise ValueError('Unsupported calendar horizon')
        self.horizon_days = horizon_days
        self.interval = minutes * 60
        self.attempts = {}
        self.entries = {}
        self.failures = {}

    def due_entities(self, now, entities, *, manual=False):
        local = now.astimezone(ISRAEL)
        today, timestamp = local.date(), local.timestamp()
        due = []
        for entity in entities:
            last_date, last_attempt = self.attempts.get(entity, (None, timestamp))
            _, count = self.failures.get(entity, (None, 0))
            interval = RETRY_SECONDS[count - 1] if count else self.interval
            if (manual and not count) or last_date != today or not 0 <= timestamp - last_attempt < interval:
                due.append(entity)
        return due

    def begin(self, now, entities):
        local = now.astimezone(ISRAEL)
        today, timestamp = local.date(), local.timestamp()
        for entity in entities:
            if self.attempts.get(entity, (None,))[0] != today and entity in self.failures:
                reason, _ = self.failures[entity]
                self.failures[entity] = reason, 0
            self.attempts[entity] = today, timestamp
        return today, today + timedelta(days=self.horizon_days)

    def success(self, entity, start, end, raw):
        events = normalize_events(raw)
        self.entries[entity] = (start, end, events)
        self.failures.pop(entity, None)

    def failure(self, entity, reason):
        previous, count = self.failures.get(entity, (None, 0))
        self.failures[entity] = reason, min(count + 1, len(RETRY_SECONDS))
        return previous != reason

    def discard_expired(self, today):
        expired = [entity for entity, (first, last, _) in self.entries.items()
                   if not first <= today < last]
        for entity in expired:
            del self.entries[entity]
        return bool(expired)

    def dump(self):
        return {
            entity: {
                "first": first.isoformat(),
                "last": last.isoformat(),
                "events": [
                    {"summary": title, "start": start.isoformat(), "end": end.isoformat()}
                    for title, start, end, _ in events
                ],
            }
            for entity, (first, last, events) in self.entries.items()
        }

    def restore(self, data, entities, today):
        """Load usable snapshots as stale until checked against the provider."""
        if not isinstance(data, dict):
            return data is not None
        allowed = set(entities)
        discarded = False
        for entity, entry in data.items():
            if entity not in allowed:
                discarded = True
                continue
            try:
                first, last = date.fromisoformat(entry["first"]), date.fromisoformat(entry["last"])
                if not first <= today < last or last - first != timedelta(days=self.horizon_days):
                    discarded = True
                    continue
                self.success(entity, first, last, entry["events"])
            except (KeyError, TypeError, ValueError, OverflowError):
                discarded = True
                continue
            self.failures[entity] = "restored", 0
        return discarded

    def snapshot(self, mapping, today):
        result = {}
        for name, entity in mapping.items():
            days = {}
            for offset in (0, 1):
                day = today + timedelta(days=offset)
                entry = self.entries.get(entity)
                if entry is not None and entry[0] <= day < entry[1]:
                    status = "stale" if entity in self.failures else "ok"
                    events = events_on(entry[2], day)
                else:
                    status, events = "unavailable", []
                days[day.isoformat()] = {"status": status, "events": events}
            result[name] = days
        return result
