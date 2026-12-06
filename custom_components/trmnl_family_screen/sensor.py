"""Encrypted ESPHome state subscriptions read these unrecorded frame blocks."""

from homeassistant.components.sensor import SensorEntity

from . import DOMAIN


class ScreenPixels(SensorEntity):
    _attr_name = "TRMNL Family Pixels"
    _attr_unique_id = "trmnl_family_screen_pixels"
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"part_0", "part_1", "part_2", "part_3", "refresh_response", "battery_frame"})

    def __init__(self, screen):
        self.screen = screen
        self.entity_id = "sensor.trmnl_family_pixels"
        if screen.profile == "parents":
            self._attr_name = "TRMNL Parents Pixels"
            self._attr_unique_id = "trmnl_parents_pixels"
            self.entity_id = "sensor.trmnl_parents_pixels"

    async def async_added_to_hass(self):
        self.screen.pixels = self

    @property
    def native_value(self):
        return self.screen.frame_id

    @property
    def extra_state_attributes(self):
        return self.screen.frame_parts


class RuntimeConfig(SensorEntity):
    _attr_name = "TRMNL Runtime Config"
    _attr_unique_id = "trmnl_runtime_config"
    _attr_should_poll = False

    def __init__(self, screen):
        self.screen = screen
        self.entity_id = "sensor.trmnl_runtime_config"
        if screen.profile == "parents":
            self._attr_name = "TRMNL Parents Runtime Config"
            self._attr_unique_id = "trmnl_parents_runtime_config"
            self.entity_id = "sensor.trmnl_parents_runtime_config"

    async def async_added_to_hass(self):
        self.screen.runtime_sensor = self

    @property
    def native_value(self):
        desired = self.screen.runtime_desired
        return desired.wire() if desired else None

    @property
    def extra_state_attributes(self):
        desired, applied = self.screen.runtime_desired, self.screen.runtime_applied
        return {"status": "waiting_for_device" if not applied else "applied" if desired == applied else "pending",
                "applied_revision": applied.revision if applied else None,
                "desired_revision": desired.revision if desired else None,
                "applied_week": list(applied.week) if applied else None,
                "desired_week": list(desired.week) if desired else None,
                "applied_clock_minutes": applied.clock_minutes if applied else None,
                "desired_clock_minutes": desired.clock_minutes if desired else None,
                "desired_content_minutes": desired.content_minutes if desired else None,
                "applied_content_minutes": applied.content_minutes if applied else None,
                "applied_gain_milli": applied.gain_milli if applied else None,
                "desired_gain_milli": desired.gain_milli if desired else None,
                "applied_offset_mv": applied.offset_mv if applied else None,
                "desired_offset_mv": desired.offset_mv if desired else None,
                "applied_deep_sleep": applied.deep_sleep if applied else None,
                "desired_deep_sleep": desired.deep_sleep if desired else None}


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        entities = []
        for screen in (hass.data.get(DOMAIN), hass.data.get(DOMAIN+"_parents")):
            if screen is None: continue
            entities.append(ScreenPixels(screen))
            if screen.runtime_entity: entities.append(RuntimeConfig(screen))
        async_add_entities(entities)
