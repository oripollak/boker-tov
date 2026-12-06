"""Pure rendering/scheduling helpers for the optional local-clock firmware."""
from base64 import b64decode, b64encode
from datetime import datetime, timedelta, timezone
import re
from PIL import Image, ImageDraw
try:
    from .layout import SIZE, israel_time
    from .runtime_settings import RuntimeSettings
except ImportError:  # standalone host tests and asset generator
    from layout import SIZE, israel_time
    from runtime_settings import RuntimeSettings

DAY_START = 6
NIGHT_START = 20

def is_day(instant):
    return DAY_START <= israel_time(instant).hour < NIGHT_START

def hourly_slot(instant):
    # UTC epoch hour avoids DST ambiguities in transport identifiers.
    return int(instant.timestamp()) // 3600

def next_morning(instant):
    now = israel_time(instant)
    result = now.replace(hour=DAY_START, minute=0, second=0, microsecond=0)
    if result <= now:
        result += timedelta(days=1)
    return result

def seconds_to_morning(instant):
    # Timestamp arithmetic, not subtraction of two same-zone aware datetimes.
    return int(next_morning(instant).timestamp() - instant.timestamp())

def render_night(renderer):
    renderer = renderer.firmware_renderer or renderer
    image = Image.new('L', SIZE, 255)
    draw = ImageDraw.Draw(image)
    draw.ellipse((304, 44, 486, 226), fill=0)
    draw.ellipse((368, 18, 514, 179), fill=255)
    for x, y, r in ((170,90,14),(248,52,8),(572,80,15),(620,164,10),(220,208,11),(530,222,9),(135,175,6),(670,105,7)):
        draw.polygon([(x,y-r),(x+3,y-3),(x+r,y),(x+3,y+3),(x,y+r),(x-3,y+3),(x-r,y),(x-3,y-3)],fill=0)
    renderer.text(draw, 'לילה טוב', 400, 275, 720, 67, bold=True, align='center')
    return renderer.monochrome(image)

class HourlyFrames:
    """Hourly transport snapshots and explicitly unconfirmed minute projections.

    Calls must be serialized by the owning Screen lock.  A local clock or night
    transition cannot be acknowledged while Wi-Fi is off.
    """
    def __init__(self, renderer, *, clock_only_after_hours=False):
        self.renderer = renderer
        self.clock_only_after_hours = clock_only_after_hours
        self.runtime = (RuntimeSettings(week=("06-22",) * 7, deep_sleep=False)
                        if clock_only_after_hours else RuntimeSettings())
        self.slot = None
        self.latest = None
        self.pending = {}
        self.confirmed = None
        self.last_ack_at = None
        self.night = None

    def needs_content(self, now):
        return self.runtime.active(now) and self.slot != self.runtime.slot(now)

    def accepts_key1(self, now):
        return True  # Explicit manual requests are independent of the automatic schedule.

    def scheduled_calendar_poll(self, now):
        return not self.clock_only_after_hours or self.runtime.active(now)

    def update_content(self, now, payload, request_id=None):
        from importlib import import_module
        transport = import_module('.transport', __package__) if __package__ else import_module('transport')
        slot = self.runtime.slot(now)
        image = self.renderer.render(payload, now)
        if self.runtime.clock_minutes != 1:
            image = self.renderer.refresh_clock(image, self.runtime.clock_time(now))
        identifier, parts = transport.frame_attributes(image.tobytes(), slot, request_id=request_id)
        token = f'{identifier}:{slot:08x}'
        item = (token, now, image)
        if self.runtime.active(now) or request_id is None:
            self.slot = slot
            self.latest = item
        self.pending[token] = item
        while len(self.pending) > 5:
            self.pending.pop(next(iter(self.pending)))
        return token, parts

    def acknowledge(self, token, now):
        item = self.pending.get(token)
        if item is None:
            return False
        if self.confirmed and item[1] < self.confirmed[1]:
            return False
        if self.confirmed and self.confirmed[0] == token:
            return False
        self.confirmed = item
        self.last_ack_at = now
        return True

    def save_confirmed(self):
        token, rendered, image = self.confirmed
        return {"token": token, "rendered": rendered.isoformat(), "ack_at": self.last_ack_at.isoformat(),
                "pixels": b64encode(image.tobytes()).decode("ascii")}

    def render_preview(self, now, payload):
        self.latest = None, now, self.renderer.render(payload, now)

    def restore_confirmed(self, data, now):
        if not isinstance(data, dict) or self.confirmed is not None:
            return
        token = data["token"]
        pixels = data["pixels"]
        frame_bytes = SIZE[0] * SIZE[1] // 8
        if (not re.fullmatch(r"[0-9a-f]{12}:[0-9a-f]{8}", token)
                or len(pixels) != 4 * ((frame_bytes + 2) // 3)):
            raise ValueError("Invalid confirmed frame")
        rendered = datetime.fromisoformat(data["rendered"])
        ack_at = datetime.fromisoformat(data["ack_at"])
        if not rendered <= ack_at <= now:
            raise ValueError("Invalid confirmed frame timestamps")
        image = Image.frombytes("1", SIZE, b64decode(pixels, validate=True))
        self.confirmed = token, rendered, image
        self.last_ack_at = ack_at

    def confirmed_night_refresh(self, now):
        if self.confirmed:
            _, rendered_at, image = self.confirmed
            if (not self.runtime.active(rendered_at)
                    and now.timestamp() < self.runtime.next_wake(rendered_at).timestamp()):
                return image
        return None

    def projection(self, now):
        if not self.runtime.active(now):
            if self.clock_only_after_hours:
                if self.confirmed:
                    return self.renderer.refresh_clock(self.confirmed[2], self.runtime.clock_time(now)), 'projected_from_last_ack'
                if self.latest:
                    return self.renderer.refresh_clock(self.latest[2], self.runtime.clock_time(now)), 'preview_unconfirmed'
                return None, 'no_frame'
            night_refresh = self.confirmed_night_refresh(now)
            if night_refresh is not None:
                return night_refresh, 'confirmed_manual_night'
            if self.night is None:
                self.night = render_night(self.renderer)
            return self.night, 'scheduled_night_unconfirmed'
        # Do not claim a previous day's frame is the physical display after sleep.
        if self.confirmed and israel_time(self.confirmed[1]).date() == israel_time(now).date():
            return self.renderer.refresh_clock(self.confirmed[2], self.runtime.clock_time(now)), 'projected_from_last_ack'
        if self.latest is not None:
            return self.renderer.refresh_clock(self.latest[2], self.runtime.clock_time(now)), 'preview_unconfirmed'
        return None, 'no_frame'
