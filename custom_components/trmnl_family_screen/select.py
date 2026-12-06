"""Selectable full refresh and clock intervals."""

from homeassistant.components.select import SelectEntity

from . import DOMAIN
from .runtime_control import RuntimeControl
from .runtime_settings import CLOCK_STEPS, CONTENT_STEPS


class RuntimeInterval(RuntimeControl, SelectEntity):
    def __init__(self, screen, key, name, options):
        super().__init__(screen, "select", key, name)
        self.key = key
        self._attr_options = [str(option) for option in options]

    @property
    def current_option(self):
        return str(getattr(self.desired, self.key)) if self.desired else None

    async def async_select_option(self, option):
        await self.screen.change_runtime({self.key: int(option)}, self._context)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        controls = []
        for screen in (hass.data.get(DOMAIN), hass.data.get(DOMAIN+"_parents")):
            if screen is None or not screen.runtime_entity: continue
            controls.extend([
            RuntimeInterval(screen, "content_minutes", "רענון תוכן (דקות)", CONTENT_STEPS),
            RuntimeInterval(screen, "clock_minutes", ("רענון מחוגים (דקות)" if screen.profile == "children" else "רענון שעון (דקות)"), CLOCK_STEPS),
            ])
        async_add_entities(controls)
