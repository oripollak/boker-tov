"""Editable weekly schedule and ADC calibration."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError

from . import DOMAIN
from .runtime_control import RuntimeControl


class RuntimeNumber(RuntimeControl, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(self, screen, key, name, minimum, maximum, boundary=None):
        super().__init__(screen, "number", key, name)
        self.key = key
        self.boundary = boundary
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum

    @property
    def native_value(self):
        if self.desired is None:
            return None
        if self.boundary is None:
            return getattr(self.desired, self.key)
        day, index = self.boundary
        return int(self.desired.week[day].split("-")[index])

    async def async_set_native_value(self, value):
        if not self.native_min_value <= value <= self.native_max_value or value % 1:
            raise HomeAssistantError("Enter a whole number in the displayed range")
        if self.boundary is None:
            await self.screen.change_runtime({self.key: int(value)}, self._context)
        else:
            await self.screen.change_runtime({}, self._context, boundary=(*self.boundary, int(value)))


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is None:
        return
    controls = []
    for screen in (hass.data.get(DOMAIN), hass.data.get(DOMAIN+'_parents')):
        if screen is None or not screen.runtime_entity: continue
        controls.extend([
        RuntimeNumber(screen, "gain_milli", "מקדם כיול × 1000", 1500, 2500),
        RuntimeNumber(screen, "offset_mv", "היסט כיול (mV)", -300, 300),
        ])
        days = ("שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון")
        for day, name in enumerate(days):
            controls.extend((
            RuntimeNumber(screen, f"wake_{day}", f"{name} · יקיצה", 0, 23, (day, 0)),
            RuntimeNumber(screen, f"sleep_{day}", f"{name} · שינה", 1, 24, (day, 1)),
            ))
    async_add_entities(controls)
