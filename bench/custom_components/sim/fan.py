from homeassistant.components.fan import FanEntity, FanEntityFeature
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimFan(d) for d in items(hass, "fan")])


class SimFan(SimEntity, FanEntity):
    def load(self, i):
        f = FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
        if self.d.get("kind") == "speed":
            f |= FanEntityFeature.SET_SPEED
        self._attr_supported_features = f
        self._attr_is_on = i.get("on", False)
        self._attr_percentage = i.get("pct", 50) if self._attr_is_on else 0
        self._last = i.get("pct", 50)

    @property
    def is_on(self):
        return self._attr_is_on

    async def async_turn_on(self, percentage=None, preset_mode=None, **kw):
        self._attr_is_on = True
        self._attr_percentage = percentage or self._last
        self.push()

    async def async_turn_off(self, **kw):
        self._attr_is_on = False; self._attr_percentage = 0; self.push()

    async def async_set_percentage(self, percentage):
        if percentage == 0:
            return await self.async_turn_off()
        self._last = percentage; self._attr_is_on = True; self._attr_percentage = percentage; self.push()
