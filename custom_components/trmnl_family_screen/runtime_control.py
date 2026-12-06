"""Shared state for native Home Assistant runtime controls."""


class RuntimeControl:
    _attr_should_poll = False

    def __init__(self, screen, domain, key, name):
        self.screen = screen
        self._attr_name = name
        self._attr_unique_id = f"{screen.entity_prefix}_runtime_{key}"
        if screen.profile == "parents":
            self._attr_name = "הורים · " + name
        self.entity_id = f"{domain}.{self._attr_unique_id}"

    async def async_added_to_hass(self):
        self.screen.runtime_controls.add(self)
        self.async_on_remove(lambda: self.screen.runtime_controls.discard(self))

    @property
    def available(self):
        return self.screen.runtime_applied is not None

    @property
    def desired(self):
        return self.screen.runtime_desired
