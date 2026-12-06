"""Deep sleep toggle for the panel."""

from homeassistant.components.switch import SwitchEntity

from . import DOMAIN
from .runtime_control import RuntimeControl


class RuntimeDeepSleep(RuntimeControl, SwitchEntity):
    def __init__(self, screen):
        super().__init__(screen, "switch", "deep_sleep", "שינה עמוקה")

    @property
    def is_on(self):
        return self.desired.deep_sleep if self.desired else None

    async def async_turn_on(self, **kwargs):
        await self.screen.change_runtime({"deep_sleep": True}, self._context)

    async def async_turn_off(self, **kwargs):
        await self.screen.change_runtime({"deep_sleep": False}, self._context)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities([RuntimeDeepSleep(screen) for screen in (hass.data.get(DOMAIN),hass.data.get(DOMAIN+"_parents")) if screen is not None and screen.runtime_entity])
