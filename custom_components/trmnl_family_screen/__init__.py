"""Render one family display image for Home Assistant and the e-paper device."""

import asyncio
from collections import deque
from datetime import timedelta
import logging
from pathlib import Path
import re
from time import monotonic

import voluptuous as vol
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from pyluach import dates, parshios

from .content import FACTS, JOKES, portion_summary
from .layout import preferred_renderer, encode_png, israel_time, shabbat_view
from .personal_agenda import PersonalCalendarCache, midnight
from .battery import BatteryCache
from .health_monitor import BatteryMonitor, DeliveryMonitor
from .source_payload import school_payload
from .transport import frame_attributes
from .hybrid import HourlyFrames
from .runtime_settings import RuntimeSettings, initial_desired, CLOCK_STEPS, CONTENT_STEPS
from .shabbat_mode import shabbat_for_refresh
from .calendar_layer import ZmanimConfig, calendar_payload
from .parents_layout import parent_renderer
from .parents_sources import parent_payload
from .parent_instance import init_parent
from .parents_data import MARKETS, validate_parent_identity
from .manual_refresh import RefreshPool, configured_entities, run_jobs

DOMAIN = "trmnl_family_screen"
LOGGER = logging.getLogger(__name__)
REQUEST_ID = re.compile(r"[0-9a-f]{32}")
REFRESH_ENTITY = vol.All(cv.entity_id, vol.Match(r"^sensor\.[a-z0-9_]+$"))


def whole_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise vol.Invalid("Expected a whole number")
    try:
        number = int(value)
    except (ValueError, OverflowError) as exc:
        raise vol.Invalid("Expected a whole number") from exc
    if isinstance(value, float) and value != number:
        raise vol.Invalid("Expected a whole number")
    return number


CHILD = vol.Schema({vol.Required("name"): cv.string, vol.Optional("place", default=""): cv.string,
                    vol.Optional("icon", default="smile"): vol.In(("smile", "butterfly", "bear"))})
PARENT = vol.Schema({
    vol.Required("names"): vol.All([cv.string], vol.Length(min=2,max=2)),
    vol.Optional("personal_calendars", default={}): {cv.string: cv.entity_id},
    vol.Optional("family_calendar"): cv.entity_id,
    vol.Optional("birthdays_calendar"): cv.entity_id,
    vol.Optional("light_entities", default=[]): [cv.entity_id],
    vol.Required("panel_ack_entity"): cv.entity_id,
    vol.Required("runtime_config_ack_entity"): cv.entity_id,
    vol.Required("battery_sample_entity"): cv.entity_id,
    vol.Optional("refresh_request_entity"): REFRESH_ENTITY,
    vol.Optional("weather_entity"): vol.Any(None, cv.entity_id),
    vol.Optional("health_notifications", default=False): cv.boolean,
    vol.Optional("sources", default={}): {vol.In(("fx","fx_eur","fx_boi","boiler","boiler_forecast","robot","temperature","humidity","lights","climate","faults","travel")): cv.entity_id},
    vol.Optional("market_entities", default={}): {vol.In(MARKETS): cv.entity_id},
    vol.Optional("manual_refresh_entities", default=[]): [cv.entity_id],
    vol.Optional("news_feeds"): {cv.string: cv.string},  # Accept existing configurations.
})
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({
    vol.Optional("parents"): PARENT,
    vol.Optional("children_enabled", default=True): cv.boolean,
    vol.Optional("data_entity", default="sensor.trmnl_family_display"): cv.entity_id,
    vol.Optional("manual_refresh_entities", default=[]): [cv.entity_id],
    vol.Optional("weather_entity", default="weather.home"): vol.Any(None, cv.entity_id),
    vol.Optional("school_children"): vol.All([cv.string], vol.Length(max=2)),
    vol.Optional("younger_children"): vol.All([CHILD], vol.Length(max=2)),
    vol.Optional("panel_ack_entity", default="sensor.trmnl_family_last_frame"): cv.entity_id,
    vol.Optional("battery_sample_entity"): vol.All(cv.entity_id, vol.Match(r"^sensor\.[a-z0-9_]+$")),
    vol.Optional("health_notifications", default=False): cv.boolean,
    vol.Optional("runtime_config_ack_entity"): vol.All(cv.entity_id, vol.Match(r"^sensor\.[a-z0-9_]+$")),
    vol.Optional("refresh_request_entity"): REFRESH_ENTITY,
    # Enable only together with compatible, tested local-clock firmware.
    vol.Optional("local_clock", default=False): cv.boolean,
    vol.Optional("calendar_enabled", default=True): cv.boolean,
    vol.Optional("personal_calendars", default={}): {cv.string: vol.All(cv.entity_id, vol.Match(r"^calendar\.[a-z0-9_]+$"))},
    vol.Optional("personal_calendar_refresh_minutes", default=30): vol.All(vol.Coerce(int), vol.Range(min=15, max=120)),
    vol.Optional("calendar_times_verified", default=False): cv.boolean,
    vol.Optional("calendar_zmanim", default={}): vol.Schema({
        vol.Optional("candle_minutes"): vol.All(vol.Coerce(int), vol.Range(min=1,max=90)),
        **{vol.Optional(k): vol.Coerce(float) for k in ("latitude", "longitude", "sunset_angle", "havdalah_angle", "dawn_angle", "minor_end_angle", "tisha_end_angle", "omer_angle")},
    }),
})}, extra=vol.ALLOW_EXTRA)


class Screen:
    def __init__(self, hass, settings, profile="children"):
        self.profile = profile
        self.namespace = DOMAIN if profile == "children" else DOMAIN + ".parents"
        self.entity_prefix = "trmnl" if profile == "children" else "trmnl_parents"
        self.hass = hass
        self.settings = settings
        fonts = Path(__file__).parent / "fonts"
        self.renderer = preferred_renderer(fonts) if profile == "children" else parent_renderer(fonts)
        if profile == "parents":
            names = set(settings["parents_names"]) | {"__family__", "__birthdays__"}
        else:
            names = set(settings["school_children"]) | {child["name"] for child in settings["younger_children"]}
        mapping = settings.get("personal_calendars", {})
        self.personal_mapping = {name: entity for name, entity in mapping.items() if name in names}
        if len(self.personal_mapping) != len(mapping):
            LOGGER.warning("Ignoring personal calendar mappings for unconfigured children")
        self.personal_entities = tuple(dict.fromkeys(self.personal_mapping.values()))
        self.personal_cache = PersonalCalendarCache(settings.get("personal_calendar_refresh_minutes", 30), 7 if profile == "parents" else 2)
        self.personal_store = Store(hass, 1, f"{self.namespace}.personal_calendars", private=True, atomic_writes=True)
        self.battery_entity = settings.get("battery_sample_entity")
        self.battery_cache = BatteryCache()
        self.battery_store = Store(hass, 1, f"{self.namespace}.battery", private=True, atomic_writes=True)
        self.confirmed_store = (Store(hass, 1, f"{self.namespace}.confirmed", private=True, atomic_writes=True)
                                if profile == "parents" else None)
        self.frame_has_battery = False
        self.delivery_monitor = DeliveryMonitor()
        self.battery_monitor = BatteryMonitor()
        self.lock = asyncio.Lock()
        self.store = Store(hass, 1, self.namespace, private=True)
        self.notes = {}
        self.forecasts = []
        self.forecast_at = None
        self.quarter = None
        self.background = None
        self.frame_id = None
        self.frame_parts = {}
        self.frames = {}
        self.acknowledged = None
        self.png = None
        self.rendered_at = None
        self.image = self.pixels = None
        self.hybrid = (HourlyFrames(self.renderer, clock_only_after_hours=profile == "parents")
                       if settings.get("local_clock", False) else None)
        self.refresh_entity = settings.get("refresh_request_entity")
        self.refresh_requests = deque(maxlen=32)
        self.refresh_running = False
        self.manual_pool = RefreshPool()
        self.manual_result = None
        self.manual_started = None
        self.runtime_entity = settings.get("runtime_config_ack_entity") if self.hybrid else None
        self.runtime_store = Store(hass, 1, f"{self.namespace}.runtime", private=True, atomic_writes=True)
        self.runtime_desired = None
        self.runtime_applied = None
        self.runtime_sensor = None
        self.runtime_controls = set()
        self.projection_kind = None
        self.calendar_cfg = ZmanimConfig(**settings.get("calendar_zmanim", {}))

    def runtime_state(self):
        return {"desired": self.runtime_desired.wire() if self.runtime_desired else None,
                "applied": self.runtime_applied.wire() if self.runtime_applied else None}

    async def load_runtime(self):
        if not self.runtime_entity:
            return
        try:
            saved = await self.runtime_store.async_load() or {}
            desired = RuntimeSettings.parse(saved["desired"]) if saved.get("desired") else None
            applied = RuntimeSettings.parse(saved["applied"]) if saved.get("applied") else None
        except (HomeAssistantError, OSError, TypeError, ValueError, AttributeError, KeyError):
            LOGGER.warning("Runtime settings store invalid; awaiting panel report")
            return
        self.runtime_desired, self.runtime_applied = desired, applied
        if applied:
            self.hybrid.runtime = applied

    def publish_runtime(self):
        if self.runtime_sensor:
            self.runtime_sensor.async_write_ha_state()
        for control in self.runtime_controls:
            control.async_write_ha_state()

    async def accept_runtime(self, raw):
        if not self.runtime_entity:
            return False
        try:
            applied = RuntimeSettings.parse(raw)
        except (ValueError, TypeError):
            return False
        before = self.runtime_state()
        desired = self.runtime_desired
        if desired is None:
            desired = applied if self.hybrid.clock_only_after_hours else initial_desired(applied)
        elif applied.revision > desired.revision:
            desired = applied
        elif applied.revision == desired.revision and applied != desired:
            LOGGER.warning("Runtime revision conflict; using panel's persisted settings")
            desired = applied
        if applied != self.runtime_applied:
            self.delivery_monitor = DeliveryMonitor()
            self.battery_monitor = BatteryMonitor()
            self.projection_kind = None
        self.runtime_applied, self.runtime_desired = applied, desired
        self.hybrid.runtime = applied
        if before == self.runtime_state():
            return False
        try:
            await self.runtime_store.async_save(self.runtime_state())
        except (HomeAssistantError, OSError):
            LOGGER.warning("Runtime settings could not be saved locally")
        self.publish_runtime()
        return True

    async def receive_runtime(self, event):
        state = event.data.get("new_state")
        if state is None:
            return
        async with self.lock:
            changed = await self.accept_runtime(state.state)
        if changed:
            await self.render()

    async def configure_runtime(self, call: ServiceCall):
        await self.change_runtime(dict(call.data), call.context)

    async def change_runtime(self, changes, context, *, boundary=None):
        if context is not None and context.user_id is not None:
            user = await self.hass.auth.async_get_user(context.user_id)
            if user is None or not user.is_admin:
                raise HomeAssistantError("Only administrators may change panel runtime settings")
        async with self.lock:
            if not self.runtime_entity or not self.runtime_applied:
                raise HomeAssistantError("Wait for compatible firmware's runtime configuration report")
            base = self.runtime_desired or self.runtime_applied
            if "week" in changes:
                changes["week"] = tuple(changes["week"])
            if boundary is not None:
                day, index, hour = boundary
                week = list(base.week)
                hours = week[day].split("-")
                hours[index] = f"{hour:02d}"
                week[day] = "-".join(hours)
                changes["week"] = tuple(week)
            try:
                proposed = base.revised(**changes)
            except (ValueError, TypeError):
                raise HomeAssistantError("Invalid runtime settings; no changes made") from None
            if proposed.wire().split("|", 2)[2] == base.wire().split("|", 2)[2]:
                return
            saved = self.runtime_state()
            saved["desired"] = proposed.wire()
            await self.runtime_store.async_save(saved)
            self.runtime_desired = proposed
            self.publish_runtime()

    async def load_personal_calendars(self):
        try:
            saved = await self.personal_store.async_load()
        except (HomeAssistantError, OSError, ValueError):
            LOGGER.warning("Personal calendar cache could not be loaded")
            return
        today = israel_time(dt_util.now()).date()
        if self.personal_cache.restore(saved, self.personal_entities, today):
            LOGGER.warning("Discarded invalid, expired or unmapped personal calendar cache data")
            self.personal_store.async_delay_save(self.personal_cache.dump, 3)

    async def fetch_personal_calendar(self, entity, first, last):
        state = self.hass.states.get(entity)
        if state is None:
            return "entity_missing"
        if state.state in ("unknown", "unavailable"):
            return "entity_unavailable"
        if not self.hass.services.has_service("calendar", "get_events"):
            return "service_unregistered"
        try:
            async with asyncio.timeout(8):
                response = await self.hass.services.async_call(
                    "calendar", "get_events", {
                        "entity_id": entity,
                        "start_date_time": midnight(first).isoformat(),
                        "end_date_time": midnight(last).isoformat(),
                    }, blocking=True, return_response=True)
        except TimeoutError:
            return "timeout"
        except HomeAssistantError:
            return "service_error"
        except Exception:
            # A provider failure must not stop rendering or expose its response.
            return "unexpected_service_error"
        try:
            self.personal_cache.success(entity, first, last, response[entity]["events"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return "invalid_response"
        return None

    async def refresh_personal_calendars(self, now, *, manual=False):
        # The existing Screen lock serializes attempts and cache updates.
        changed = self.personal_cache.discard_expired(now.date())
        due = self.personal_cache.due_entities(now, self.personal_entities, manual=manual)
        if due:
            first, last = self.personal_cache.begin(now, due)
            reasons = await asyncio.gather(
                *(self.fetch_personal_calendar(entity, first, last) for entity in due)
            )
            for entity, reason in zip(due, reasons, strict=True):
                if reason is None:
                    changed = True
                elif self.personal_cache.failure(entity, reason):
                    LOGGER.warning("Personal calendar %d refresh failed (%s)",
                                   self.personal_entities.index(entity) + 1, reason)
        if changed:
            self.personal_store.async_delay_save(self.personal_cache.dump, 3)
        if not due:
            return "backoff_or_no_calendars"
        return "calendar_attempted" if any(reasons) else "calendar_fetched"

    async def load_battery(self):
        if self.battery_entity:
            try:
                saved = await self.battery_store.async_load()
                self.battery_cache.restore_last_good(saved, dt_util.now())
            except (HomeAssistantError, OSError, ValueError):
                LOGGER.warning("Saved battery sample could not be loaded")

    async def load_confirmed(self):
        try:
            saved = await self.confirmed_store.async_load()
            self.hybrid.restore_confirmed(saved, dt_util.now())
        except (HomeAssistantError, OSError, TypeError, ValueError, KeyError):
            LOGGER.warning("Saved parents frame could not be loaded")

    def ingest_battery(self, value, now):
        previous = self.battery_cache.last_good
        self.battery_cache.ingest(value, now)
        if self.battery_cache.last_good != previous:
            self.battery_store.async_delay_save(self.battery_cache.dump_last_good, 3)

    def battery_max_age(self):
        return max(7200, (self.hybrid.runtime.content_minutes + 60) * 60) if self.hybrid else 7200

    async def receive_battery(self, event):
        state = event.data.get("new_state")
        if state is None:
            return
        now = israel_time(dt_util.now())
        previous = self.battery_cache.timestamp
        self.ingest_battery(state.state, now)
        if self.image:
            self.image.async_write_ha_state()
        if (self.profile != "children" or self.hybrid is None or self.frame_has_battery
                or self.battery_cache.timestamp == previous or self.battery_cache.snapshot(now) is None):
            return
        async with self.lock:
            now = israel_time(dt_util.now())
            if (not self.frame_has_battery and not self.frame_parts.get("refresh_response")
                    and self.hybrid.runtime.active(now)
                    and self.hybrid.slot == self.hybrid.runtime.slot(now)):
                # The wake slot may have been generated before the panel joined Wi-Fi.
                await self.render_hybrid(now, refresh_battery=True)

    async def refresh_forecast(self, now):
        try:
            entity = self.settings.get("weather_entity")
            if not entity:
                return "not_configured"
            async with asyncio.timeout(5):
                result = await self.hass.services.async_call("weather", "get_forecasts", {
                    "entity_id": entity, "type": "daily"
                }, blocking=True, return_response=True)
            forecasts = result[entity]["forecast"]
            if not isinstance(forecasts, list) or any(not isinstance(item, dict) for item in forecasts):
                raise ValueError("Invalid forecast")
            self.forecasts = forecasts
            self.forecast_at = now
            return "forecast_returned"
        except TimeoutError:
            return "timeout"
        except Exception:
            LOGGER.debug("Daily forecast temporarily unavailable")
            return "failed"

    async def manual_update_entity(self, entity):
        if not self.hass.services.has_service("homeassistant", "update_entity"):
            return "service_unavailable"
        if self.hass.states.get(entity) is None:
            return "entity_missing"
        await self.hass.services.async_call("homeassistant", "update_entity",
                                            {"entity_id": entity}, blocking=True)
        return "update_requested"

    async def manual_school(self):
        if not self.hass.services.has_service("mashov", "refresh_now"):
            return "service_unavailable"
        await self.hass.services.async_call("mashov", "refresh_now", {}, blocking=True)
        return "refresh_requested"

    async def manual_battery(self, requested_at):
        if not self.battery_entity:
            return "not_configured"
        # The firmware requests a fresh sample after synchronizing its clock.
        # Read the HA state as well as the cache to avoid event ordering races.
        for _ in range(32):
            now = dt_util.now()
            state = self.hass.states.get(self.battery_entity)
            if state is not None:
                self.ingest_battery(state.state, now)
            stamp = self.battery_cache.timestamp
            if stamp is not None and stamp >= int(requested_at.timestamp()):
                return "sample_received" if self.battery_cache.percent is not None else "sample_invalid"
            await asyncio.sleep(.25)
        return "no_fresh_sample"

    async def refresh_manual_sources(self, now):
        pool = self.manual_pool
        jobs = {"calendars": lambda: pool.call(
            ("calendars", self.profile), lambda: self.refresh_personal_calendars(now, manual=True), 10),
            "battery": lambda: pool.call(("battery", self.profile), lambda: self.manual_battery(now), 9)}
        if self.profile == "parents" and self.children_screen is not None:
            child = self.children_screen
            async def child_calendars():
                async with child.lock:
                    return await child.refresh_personal_calendars(now, manual=True)
            jobs["child_calendars"] = lambda: pool.call(("child_cache_from_parent",), child_calendars, 10)

        async def school():
            entity = self.settings.get("data_entity")
            result = await pool.call("mashov", self.manual_school, 10)
            if result["status"] == "refresh_requested":
                data_result = await pool.call(("entity", entity),
                                             lambda: self.manual_update_entity(entity), 4)
                return {**result, "school_payload": data_result}
            return result
        if self.settings.get("school_children") and self.settings.get("data_entity"):
            jobs["school"] = school
        parent = self.parent_config if self.profile == "parents" else None
        targets = configured_entities(self.settings, parent)
        for label, entity in targets.items():
            if label == "weather":
                continue
            jobs[label] = lambda entity=entity: pool.call(("entity", entity),
                                                           lambda: self.manual_update_entity(entity), 10)
        async def weather():
            entity = self.settings["weather_entity"]
            result = await pool.call(("entity", entity), lambda: self.manual_update_entity(entity), 6)
            started = monotonic()
            forecast = await self.refresh_forecast(dt_util.now())
            forecast_seconds = round(monotonic() - started, 3)
            return {"status": forecast, "current": result, "forecast_seconds": forecast_seconds,
                    "seconds": round(result["seconds"] + forecast_seconds, 3)}
        if self.settings.get("weather_entity"):
            jobs["weather"] = weather
        return await run_jobs(jobs, timeout=16)

    async def content(self, now, *, manual=False, forecast_prepared=False):
        if not forecast_prepared and (manual or self.forecast_at is None or now - self.forecast_at >= timedelta(minutes=15)):
            await self.refresh_forecast(now)
        source = self.settings.get("data_entity")
        state = self.hass.states.get(source) if source else None
        raw = state.attributes.get("frame", "") if state else ""
        school_names = self.settings["school_children"]
        payload = school_payload(raw, now.date().isoformat(), school_names)
        payload["children"] = [child for child in payload["children"] if child["name"] in school_names]
        payload["personal_agenda"] = self.personal_cache.snapshot(self.personal_mapping, now.date())
        if self.battery_entity:
            battery = self.hass.states.get(self.battery_entity)
            if battery is not None:
                self.ingest_battery(battery.state, now)
            payload["battery_percent"] = self.battery_cache.snapshot(now, max_age=self.battery_max_age())
        payload["younger"] = self.settings["younger_children"]
        payload["forecasts"] = (self.forecasts if self.forecast_at and
                                now - self.forecast_at <= timedelta(hours=3) else [])
        payload["notes"] = {name: note["text"] for name, note in self.notes.items()
                            if note["date"] == now.date().isoformat()}
        payload["fact"] = FACTS[now.date().toordinal() % len(FACTS)]
        payload["joke"] = JOKES[now.date().toordinal() % len(JOKES)]
        payload["shabbat_mode"] = (shabbat_for_refresh(now, self.hybrid.runtime, self.calendar_cfg)
                                   if self.hybrid else shabbat_view(now, self.calendar_cfg))
        if payload["shabbat_mode"]:
            saturday = now.date() + timedelta(days=1 if now.weekday() == 4 else 0)
            hebrew = dates.GregorianDate.from_pydate(saturday)
            name = parshios.getparsha_string(hebrew, israel=True, hebrew=True)
            if name:
                summary = portion_summary(name)
                payload["portion"] = {"name": name, "summary": summary}
        if self.settings.get("calendar_enabled", True):
            cal = calendar_payload(now, self.calendar_cfg, verified_times=self.settings.get("calendar_times_verified", False))
            payload["calendar"] = cal
            payload["hebrew_date"] = cal["hebrew_date"]
            if cal["memorial"]:
                payload["joke"] = ""
        return parent_payload(self, payload, now) if self.profile == "parents" else payload

    async def render(self, now=None):
        async with self.lock:
            now = israel_time(now or dt_util.now())
            if self.hybrid is None or self.hybrid.scheduled_calendar_poll(now):
                await self.refresh_personal_calendars(now)
            if self.hybrid is not None:
                await self.render_hybrid(now)
                return
            quarter = int(now.timestamp()) // (15 * 60)
            refresh_content = quarter != self.quarter
            payload = await self.content(now) if refresh_content else None

            def draw():
                if payload is not None:
                    image = self.renderer.render(payload, now)
                else:
                    image = self.renderer.refresh_clock(self.background, now)
                frame_id, parts = frame_attributes(image.tobytes(), quarter)
                return image, frame_id, parts, encode_png(image)

            image, frame_id, parts, png = await self.hass.async_add_executor_job(draw)
            if refresh_content:
                self.background = image
                self.quarter = quarter
            elif frame_id == self.frame_id:
                return
            self.frame_id, self.frame_parts = frame_id, parts
            self.frames[frame_id] = (now, png)
            while len(self.frames) > 5:
                next_id = next(key for key in self.frames if key != self.acknowledged)
                self.frames.pop(next_id)
            if self.pixels:
                self.pixels.async_write_ha_state()
            if self.acknowledged is None:
                self.publish_image(frame_id)

    async def receive_refresh(self, event):
        state = event.data.get("new_state")
        if (state is None or state.entity_id != self.refresh_entity
                or state.context.user_id is not None or not REQUEST_ID.fullmatch(state.state)):
            return
        request_id = state.state
        if self.refresh_running or request_id in self.refresh_requests:
            return
        self.refresh_running = True
        self.refresh_requests.append(request_id)
        received_at = dt_util.now()
        arrived = monotonic()
        try:
            async with self.lock:
                now = israel_time(dt_util.now())
                if not self.hybrid.accepts_key1(now):
                    return
                self.manual_started = arrived
                started = monotonic()
                sources = await self.refresh_manual_sources(received_at)
                self.manual_result = {"request_id": request_id, "received_at": received_at.isoformat(),
                                      "sources": sources, "lock_wait_seconds": round(started - arrived, 3),
                                      "source_seconds": round(monotonic() - started, 3)}
                await self.render_hybrid(israel_time(dt_util.now()), request_id, forecast_prepared=True)
                self.manual_result.update(frame=self.frame_id,
                                          frame_seconds=round(monotonic() - self.manual_started, 3))
                if self.image:
                    self.image.publish()
        finally:
            self.refresh_running = False

    async def render_hybrid(self, now, request_id=None, *, refresh_battery=False, forecast_prepared=False):
        # The caller holds the lock across source reads, rendering and publication.
        if refresh_battery or (request_id and self.hybrid.accepts_key1(now)) or self.hybrid.needs_content(now):
            payload = await self.content(now, manual=request_id is not None, forecast_prepared=forecast_prepared)
            if request_id:
                now = israel_time(dt_util.now())
                if not self.hybrid.accepts_key1(now):
                    return
            self.frame_id, self.frame_parts = await self.hass.async_add_executor_job(
                self.hybrid.update_content, now, payload, request_id
            )
            if self.profile == "children":
                self.frame_has_battery = payload.get("battery_percent") is not None
                self.frame_parts["battery_frame"] = self.frame_id if self.frame_has_battery else ""
            if request_id:
                self.frame_parts["refresh_response"] = f"{request_id}:{self.frame_id}"
            if self.pixels:
                self.pixels.async_write_ha_state()
        elif self.profile == "parents" and self.hybrid.confirmed is None and self.hybrid.latest is None:
            payload = await self.content(now)
            await self.hass.async_add_executor_job(self.hybrid.render_preview, now, payload)
        await self.publish_projection(now)

    async def publish_projection(self, now, *, acknowledged=False):
        if not acknowledged and not self.hybrid.clock_only_after_hours and not self.hybrid.runtime.active(now):
            kind = ("confirmed_manual_night" if self.hybrid.confirmed_night_refresh(now) is not None
                    else "scheduled_night_unconfirmed")
            if self.projection_kind == kind:
                return
        def draw():
            image, kind = self.hybrid.projection(now)
            return (encode_png(image) if image is not None else None), kind
        png, self.projection_kind = await self.hass.async_add_executor_job(draw)
        if png is not None:
            self.png = png
            self.rendered_at = now
            if self.image:
                self.image.publish()

    def publish_image(self, frame_id):
        self.rendered_at, self.png = self.frames[frame_id]
        if self.image:
            self.image.publish()

    async def receive_ack(self, event):
        state = event.data.get("new_state")
        if self.hybrid is not None:
            if state:
                async with self.lock:
                    now = israel_time(dt_util.now())
                    if self.hybrid.acknowledge(state.state, now):
                        if self.manual_result and self.manual_result.get("frame") == state.state:
                            self.manual_result.update(ack_at=now.isoformat(), ack_seconds=round(monotonic() - self.manual_started, 3))
                        if self.confirmed_store is not None:
                            self.confirmed_store.async_delay_save(self.hybrid.save_confirmed, 3)
                        await self.publish_projection(now, acknowledged=True)
            return
        if state and state.state in self.frames:
            self.acknowledged = state.state
            self.publish_image(self.acknowledged)

    async def check_health(self, _scheduled):
        # Optional HA-local notifications; independent of rendering, no device actions.
        if self.hybrid is None or not self.hass.is_running:
            return
        if not (self.hass.services.has_service("persistent_notification", "create")
                and self.hass.services.has_service("persistent_notification", "dismiss")):
            return
        from homeassistant.components import persistent_notification as notices
        async with self.lock:
            now = israel_time(dt_util.now())
            confirmed = self.hybrid.confirmed
            delivery = self.delivery_monitor.observe(
                now, self.frame_id, confirmed[0] if confirmed else None, self.hybrid.last_ack_at,
                active=self.hybrid.runtime.active(now), slot=self.hybrid.runtime.slot(now),
                slot_start=self.hybrid.runtime.frame_start(now), previous_slot=self.hybrid.runtime.previous_slot(now))
            if delivery == "clear":
                notices.async_dismiss(self.hass, f"{self.entity_prefix}_delivery_failure")
            elif delivery in ("frame_missing", "ack_missing"):
                detail = ("לא נוצר פריים תקין למחזור הנוכחי."
                          if delivery == "frame_missing" else
                          "קיים פריים למחזור הנוכחי, אך לא התקבל אישור תואם מהמסך.")
                notices.async_create(
                    self.hass, "שני עדכוני תוכן רצופים לא אומתו. " + detail +
                    " יש לבדוק את כלי האבחון והקיט. לא בוצע אתחול אוטומטי.",
                    title="TRMNL – תקלה במסירת תמונה", notification_id=f"{self.entity_prefix}_delivery_failure")
            if self.battery_entity and self.hybrid.runtime.active(now):
                state = self.hass.states.get(self.battery_entity)
                if state is not None:
                    self.ingest_battery(state.state, now)
                battery = self.battery_monitor.observe(
                    now, self.battery_cache.timestamp, self.battery_cache.percent,
                    period_minutes=max(60, self.hybrid.runtime.content_minutes))
                if battery == "clear":
                    notices.async_dismiss(self.hass, f"{self.entity_prefix}_low_battery")
                elif battery == "low":
                    notices.async_create(
                        self.hass, "שתי מדידות רצופות הראו 20% או פחות (אומדן). יש לטעון את הקיט.",
                        title="TRMNL – סוללה חלשה", notification_id=f"{self.entity_prefix}_low_battery")

    async def set_note(self, call: ServiceCall):
        if call.context.user_id is not None:
            user = await self.hass.auth.async_get_user(call.context.user_id)
            if user is None or not user.is_admin:
                raise HomeAssistantError("Only a Home Assistant administrator can change these notes")
        allowed = set(self.settings["school_children"]) | {c["name"] for c in self.settings["younger_children"]}
        if call.data["child"] not in allowed:
            raise HomeAssistantError("Unknown child")
        name = call.data["child"]
        text = " ".join(call.data["message"].split())
        if text:
            show_on = israel_time(dt_util.now()).date() + timedelta(days=call.data["days_ahead"])
            self.notes[name] = {"text": text, "date": show_on.isoformat()}
        else:
            self.notes.pop(name, None)
        self.store.async_delay_save(lambda: self.notes, 3)


async def async_setup(hass: HomeAssistant, config):
    if DOMAIN not in config:
        return True
    settings = config[DOMAIN]
    cfg = settings.get("parents")
    children_enabled = settings["children_enabled"]
    if children_enabled and not {"school_children", "younger_children"} <= settings.keys():
        raise HomeAssistantError("Configure school_children and younger_children for the children screen")
    if children_enabled:
        names = settings["school_children"] + [child["name"] for child in settings["younger_children"]]
        if any(not name.strip() for name in names) or len(set(names)) != len(names):
            raise HomeAssistantError("Use distinct non-empty names on the children screen")
    if not children_enabled and not cfg:
        raise HomeAssistantError("Configure at least one screen")
    child_settings = settings if children_enabled else {}
    refresh_a = child_settings.get("refresh_request_entity")
    refresh_b = cfg.get("refresh_request_entity") if cfg else None
    telemetry = {profile.get(key) for profile in (child_settings, cfg or {})
                 for key in ("panel_ack_entity", "runtime_config_ack_entity", "battery_sample_entity")}
    if refresh_a and not settings["local_clock"]:
        raise HomeAssistantError("KEY1 requires local_clock on the children screen")
    if ((refresh_a and refresh_a == refresh_b)
            or any(entity in telemetry for entity in (refresh_a, refresh_b) if entity)):
        raise HomeAssistantError("Use distinct KEY1 request and telemetry entities for each screen")
    child_telemetry = [child_settings[key] for key in ("panel_ack_entity", "runtime_config_ack_entity", "battery_sample_entity") if key in child_settings]
    if len(set(child_telemetry)) != len(child_telemetry):
        raise HomeAssistantError("Use distinct ACK, runtime and battery entities for the children screen")
    if cfg:
        try:
            validate_parent_identity(child_settings, cfg)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from None
    screen = None
    if children_enabled:
        screen = Screen(hass, child_settings)
        screen.notes = await screen.store.async_load() or {}
        await screen.load_personal_calendars()
        await screen.load_runtime()
        await screen.load_battery()
        hass.data[DOMAIN] = screen
    parent = None
    if cfg:
        ps = dict(settings, **{k:cfg[k] for k in ("panel_ack_entity","runtime_config_ack_entity","battery_sample_entity","health_notifications")})
        ps.update(local_clock=True, parents_names=cfg["names"], personal_calendars=dict(cfg["personal_calendars"]))
        ps["refresh_request_entity"] = refresh_b
        ps["manual_refresh_entities"] = cfg.get("manual_refresh_entities", [])
        ps["weather_entity"] = cfg.get("weather_entity", child_settings.get("weather_entity"))
        if screen is None:
            ps.update(school_children=[], younger_children=[], data_entity=None)
        if cfg.get("family_calendar"): ps["personal_calendars"]["__family__"] = cfg["family_calendar"]
        if cfg.get("birthdays_calendar"): ps["personal_calendars"]["__birthdays__"] = cfg["birthdays_calendar"]
        parent = init_parent(Screen, hass, ps, cfg, screen)
        if screen is not None:
            parent.manual_pool = screen.manual_pool
        await parent.load_personal_calendars()
        await parent.load_runtime()
        await parent.load_battery()
        await parent.load_confirmed()
        hass.data[DOMAIN+"_parents"] = parent
    if screen is not None:
        hass.services.async_register(DOMAIN, "set_note", screen.set_note, schema=vol.Schema({
            vol.Required("child"): cv.string,
            vol.Required("message"): vol.All(cv.string, vol.Length(max=120)),
            vol.Optional("days_ahead", default=0): vol.In((0, 1)),
        }))
    async def configure_runtime(call):
        changes = dict(call.data)
        target = changes.pop("display", "children")
        chosen = parent if target == "parents" else screen
        if chosen is None:
            raise HomeAssistantError(f"The {target} screen is not configured")
        await chosen.change_runtime(changes, call.context)
    hass.services.async_register(DOMAIN, "configure_runtime", configure_runtime, schema=vol.Schema({
        vol.Optional("display", default="children"): vol.In(("children","parents")),
        vol.Optional("week"): vol.All([cv.string], vol.Length(min=7, max=7)),
        vol.Optional("gain_milli"): vol.All(whole_number, vol.Range(min=1500, max=2500)),
        vol.Optional("offset_mv"): vol.All(whole_number, vol.Range(min=-300, max=300)),
        vol.Optional("clock_minutes"): vol.All(whole_number, vol.In(CLOCK_STEPS)),
        vol.Optional("content_minutes"): vol.All(whole_number, vol.In(CONTENT_STEPS)),
        vol.Optional("deep_sleep"): cv.boolean,
    }))
    screens = [item for item in (screen, parent) if item is not None]
    platforms = ("sensor", "image")
    if any(item.runtime_entity for item in screens):
        platforms += ("number", "select", "switch")
    for domain in platforms:
        hass.async_create_task(async_load_platform(hass, domain, DOMAIN, {}, config))
    for item in screens:
        if item.runtime_entity:
            async_track_state_change_event(hass, [item.runtime_entity], item.receive_runtime)
            state = hass.states.get(item.runtime_entity)
            if state:
                await item.accept_runtime(state.state)
        async_track_state_change_event(hass, [item.settings["panel_ack_entity"]], item.receive_ack)
        if item.refresh_entity:
            async_track_state_change_event(hass, [item.refresh_entity], item.receive_refresh)
        if item.battery_entity:
            async_track_state_change_event(hass, [item.battery_entity], item.receive_battery)
        async_track_time_change(hass, item.render, second=2)
        if item.hybrid is not None and item.settings.get("health_notifications", False):
            async_track_time_change(hass, item.check_health, second=30)
        if hass.is_running:
            hass.async_create_task(item.render())
        else:
            async def update(_event, target=item):
                await target.render()
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, update)
    return True
