"""Versioned, non-secret panel settings. Monday-first, local whole hours."""
from dataclasses import dataclass, replace
from datetime import timedelta
import re
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Jerusalem')
LEGACY_WEEK = ('06-20',) * 7
CLOCK_STEPS = (1, 2, 5, 10, 15)
CONTENT_STEPS = (15, 30, 60, 120, 180)
MAX_REV = 2147483647


@dataclass(frozen=True)
class RuntimeSettings:
    revision: int = 0
    week: tuple = LEGACY_WEEK
    gain_milli: int = 2000
    offset_mv: int = 0
    clock_minutes: int = 1
    deep_sleep: bool = True
    content_minutes: int = 60

    def __post_init__(self):
        if (type(self.revision) is not int or not 0 <= self.revision <= MAX_REV
                or len(self.week) != 7 or not all(isinstance(v, str) and re.fullmatch(r'[0-9]{2}-[0-9]{2}', v)
                    and 0 <= int(v[:2]) < int(v[3:]) <= 24 for v in self.week)
                or type(self.gain_milli) is not int or not 1500 <= self.gain_milli <= 2500
                or type(self.offset_mv) is not int or not -300 <= self.offset_mv <= 300
                or type(self.clock_minutes) is not int or self.clock_minutes not in CLOCK_STEPS
                or type(self.deep_sleep) is not bool
                or type(self.content_minutes) is not int or self.content_minutes not in CONTENT_STEPS):
            raise ValueError('Invalid runtime settings')

    def wire(self):
        return (f'v2|{self.revision}|{",".join(self.week)}|{self.gain_milli}|'
                f'{self.offset_mv}|{self.clock_minutes}|{int(self.deep_sleep)}|{self.content_minutes}')

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, str) or len(raw) > 100:
            raise ValueError('Invalid runtime settings message')
        version, rev, week, gain, offset, clock, sleep, content = raw.split('|')
        if version != 'v2' or sleep not in ('0', '1'):
            raise ValueError('Unsupported runtime settings')
        result = cls(int(rev), tuple(week.split(',')), int(gain), int(offset), int(clock), sleep == '1', int(content))
        if result.wire() != raw:
            raise ValueError('Noncanonical runtime settings')
        return result

    def active(self, instant):
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError('Aware timestamp required')
        local = instant.astimezone(TZ)
        start, end = map(int, self.week[local.weekday()].split('-'))
        return start <= local.hour < end

    def frame_start(self, instant):
        """Elapsed-time cadence anchored at the day's local wake."""
        local = instant.astimezone(TZ)
        wake = self.wake_at(local)
        minute = int(instant.timestamp()) // 60
        return (minute - (minute - int(wake.timestamp()) // 60) % self.content_minutes) * 60

    def wake_at(self, local):
        hour = int(self.week[local.weekday()][:2])
        return local.replace(hour=hour, minute=0, second=0, microsecond=0, fold=0)

    def slot(self, instant):
        start = self.frame_start(instant)
        # Keep existing transport IDs for the default hourly setting.
        return start // 3600 if self.content_minutes == 60 else start // 60

    def next_refresh(self, instant):
        local = instant.astimezone(TZ)
        start = self.frame_start(local)
        candidate = local.fromtimestamp(start + self.content_minutes * 60, TZ)
        if candidate.date() == local.date() and self.active(candidate):
            return candidate
        return self.next_wake(local)

    def previous_slot(self, instant):
        local = instant.astimezone(TZ)
        start = self.frame_start(local)
        previous = local.fromtimestamp(start - self.content_minutes * 60, TZ)
        if previous.date() == local.date() and self.active(previous):
            return self.slot(previous)
        return None

    def clock_time(self, instant):
        local = instant.astimezone(TZ)
        return local.replace(minute=local.minute - local.minute % self.clock_minutes, second=0, microsecond=0)

    def next_wake(self, instant):
        local = instant.astimezone(TZ)
        for offset in (0, 1):
            day = local.date() + timedelta(days=offset)
            candidate = self.wake_at(local.replace(year=day.year, month=day.month, day=day.day))
            # Round-trip through UTC resolves nonexistent local times on DST start.
            candidate = candidate.fromtimestamp(candidate.timestamp(), TZ)
            if candidate.timestamp() > instant.timestamp():
                return candidate
        raise ValueError('No next wake')

    def revised(self, **changes):
        return replace(self, revision=self.revision + 1, **changes)


def initial_desired(applied):
    if applied.revision != 0 or applied.week[4].endswith('-24'):
        return applied
    week = list(applied.week)
    week[4] = week[4][:3] + '24'
    return applied.revised(week=tuple(week))
