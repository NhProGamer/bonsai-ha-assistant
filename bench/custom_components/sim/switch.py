from homeassistant.components.switch import SwitchEntity
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimSwitch(d) for d in items(hass, "switch")])


class SimSwitch(SimEntity, SwitchEntity):
    def load(self, i):
        self._attr_is_on = i.get("on", False)

    async def async_turn_on(self, **kw):
        self._attr_is_on = True; self.push()

    async def async_turn_off(self, **kw):
        self._attr_is_on = False; self.push()
