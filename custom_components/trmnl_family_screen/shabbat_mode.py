"""Shabbat display window aligned to existing hourly content updates."""
from datetime import datetime, timedelta

try:
    from .calendar_layer import TZ, ZmanimConfig, solar
except ImportError:  # standalone host tests
    from calendar_layer import TZ, ZmanimConfig, solar


def shabbat_bounds(saturday, cfg=ZmanimConfig()):
    """Actual calendar estimates, with the same rounding as displayed times."""
    if saturday.weekday() != 5:
        raise ValueError("Expected Saturday")
    entry = solar(saturday - timedelta(days=1), cfg, cfg.sunset_angle)
    end = solar(saturday, cfg, cfg.havdalah_angle)
    if entry is None or end is None:
        return None, None
    entry = (entry - timedelta(minutes=cfg.candle_minutes)).replace(second=0, microsecond=0)
    if end.second or end.microsecond:
        end += timedelta(minutes=1)
    return entry, end.replace(second=0, microsecond=0)


def shabbat_display_bounds(saturday, cfg=ZmanimConfig()):
    """Floor candle time, ceil havdalah; exact whole hours stay unchanged."""
    entry, end = shabbat_bounds(saturday, cfg)
    if entry is None or end is None:
        return None, None
    start_hour = entry.replace(minute=0, second=0, microsecond=0)
    end_hour = end.replace(minute=0, second=0, microsecond=0)
    if end > end_hour:
        end_hour += timedelta(hours=1)
    return start_hour, end_hour


def shabbat_view(now: datetime, cfg=ZmanimConfig()) -> bool:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required")
    now = now.astimezone(TZ)
    if now.weekday() not in (4, 5):
        return False
    saturday = now.date() + timedelta(days=now.weekday() == 4)
    start, end = shabbat_display_bounds(saturday, cfg)
    return start is not None and start <= now < end


def shabbat_for_refresh(now, runtime, cfg=ZmanimConfig()):
    """Last scheduled active refresh before entry; first at/after exit."""
    now = now.astimezone(TZ)
    if now.weekday() not in (4, 5):
        return False
    saturday = now.date() + timedelta(days=now.weekday() == 4)
    entry, end = shabbat_bounds(saturday, cfg)
    if entry is None or end is None:
        return False
    start = datetime.fromtimestamp(runtime.frame_start(now), TZ)
    following = runtime.next_refresh(now)
    return start < end and entry < following
