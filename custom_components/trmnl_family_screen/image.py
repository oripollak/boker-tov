"""Home Assistant picture entity backed by the frame prepared for the display."""

from datetime import datetime, timezone

from homeassistant.components.image import ImageEntity
from homeassistant.util import dt as dt_util

from . import DOMAIN


class ScreenImage(ImageEntity):
    _attr_name = "TRMNL Family Screen"
    _attr_unique_id = "trmnl_family_screen_image"
    _attr_content_type = "image/png"
    _attr_should_poll = False

    def __init__(self, hass, screen):
        super().__init__(hass)
        self.screen = screen
        if screen.profile == "parents":
            self._attr_name = "TRMNL Parents Screen"
            self._attr_unique_id = "trmnl_parents_screen_image"
            self.entity_id = "image.trmnl_parents_screen"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.screen.image = self
        self.publish()

    def publish(self):
        self._attr_image_last_updated = self.screen.rendered_at
        if self.hass and self.entity_id:
            self.async_write_ha_state()

    @property
    def extra_state_attributes(self):
        hybrid = self.screen.hybrid
        data = {
            "projection_kind": self.screen.projection_kind,
            "active_schedule": list(hybrid.runtime.week),
            "active_content_minutes": hybrid.runtime.content_minutes,
            "last_frame_ack_at": hybrid.last_ack_at.isoformat() if hybrid.last_ack_at else None,
            "last_frame_ack": hybrid.confirmed[0] if hybrid.confirmed else None,
        } if hybrid is not None else {}
        if self.screen.battery_entity:
            last_good = self.screen.battery_cache.last_good
            if last_good:
                stamp, percent = last_good
                data.update(battery_last_good_percent=percent,
                            battery_last_good_sampled_at=datetime.fromtimestamp(stamp, timezone.utc).isoformat())
            data["battery_sample_fresh"] = self.screen.battery_cache.snapshot(
                dt_util.now(), max_age=self.screen.battery_max_age()) is not None
        if self.screen.manual_result:
            data["last_manual_refresh"] = self.screen.manual_result
        return data

    async def async_image(self):
        return self.screen.png


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities([ScreenImage(hass, screen) for screen in (hass.data.get(DOMAIN),hass.data.get(DOMAIN+"_parents")) if screen is not None])
