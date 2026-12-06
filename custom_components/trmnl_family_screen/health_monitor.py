"""Pure opt-in alert policy; no HA imports, network calls or device actions."""
from math import isfinite
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Jerusalem')
GRACE_SECONDS = 10 * 60
MAX_SAMPLE_AGE = 2 * 3600


class DeliveryMonitor:
    """Count missed distinct consecutive daytime hours, not disconnected minutes."""

    def __init__(self):
        self.first_slot = None
        self.last_slot = None
        self.last_missed = None
        self.misses = 0
        self.active = None  # None: reconcile a notification left before HA restart.

    def observe(self, now, frame, ack, ack_at, *, active=None, slot=None, slot_start=None, previous_slot=None):
        if now.tzinfo is None:
            raise ValueError('Aware time required')
        epoch = now.timestamp()
        if slot is None:
            slot = int(epoch) // 3600
            slot_start = slot * 3600
            previous_slot = slot - 1
        if self.last_slot is not None and slot < self.last_slot:
            return None
        self.last_slot = slot
        if not (6 <= now.astimezone(TZ).hour < 20 if active is None else active):
            self.misses = 0
            self.last_missed = None
            return None  # Keep an outstanding alert until a real ACK arrives.
        if self.first_slot is None:
            self.first_slot = slot
        expected = isinstance(frame, str) and len(frame) == 21 and frame[12:] == f':{slot:08x}'
        expected = expected and all(c in '0123456789abcdef' for c in frame[:12])
        received = ack_at.timestamp() if ack_at is not None and ack_at.tzinfo is not None else None
        good = expected and ack == frame and received is not None and slot_start-5 <= received <= epoch+5
        if good:
            self.misses = 0
            self.last_missed = None
            if self.active is not False:
                self.active = False
                return 'clear'
            return None
        # The first daytime slot after HA start may already have been delivered
        # before startup. Do not count it without an observed ACK.
        if slot == self.first_slot or epoch-slot_start < GRACE_SECONDS or self.last_missed == slot:
            return None
        self.misses = self.misses + 1 if self.last_missed is not None and self.last_missed == previous_slot else 1
        self.last_missed = slot
        if self.misses >= 2 and self.active is not True:
            self.active = True
            return 'ack_missing' if expected else 'frame_missing'
        return None


class BatteryMonitor:
    """Two fresh hourly readings at/below 20%; one at/above 25% clears."""

    def __init__(self):
        self.last_stamp = None
        self.low_slot = None
        self.low_count = 0
        self.active = None

    def observe(self, now, stamp, percent, *, period_minutes=60):
        if now.tzinfo is None:
            raise ValueError('Aware time required')
        if not isinstance(stamp, int) or not -5 <= now.timestamp()-stamp <= max(MAX_SAMPLE_AGE, (period_minutes+60)*60):
            return None
        if self.last_stamp is not None and stamp <= self.last_stamp:
            return None
        self.last_stamp = stamp
        slot = stamp // 3600
        if not isinstance(percent, (int, float)) or not isfinite(percent) or not 0 <= percent <= 100:
            self.low_count = 0
            self.low_slot = None
            return None  # Invalid/unavailable is not an empty battery or recovery.
        if percent >= 25:
            self.low_count = 0
            self.low_slot = None
            if self.active is not False:
                self.active = False
                return 'clear'
        elif percent <= 20:
            if slot != self.low_slot:
                self.low_count = self.low_count + 1 if self.low_slot is not None and 0 < slot-self.low_slot <= period_minutes//60 else 1
                self.low_slot = slot
                if self.low_count >= 2 and self.active is not True:
                    self.active = True
                    return 'low'
        else:
            self.low_count = 0
            self.low_slot = None
        return None
