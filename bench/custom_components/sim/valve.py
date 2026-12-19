from homeassistant.components.valve import ValveEntity, ValveEntityFeature, ValveDeviceClass
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimValve(d) for d in items(hass, "valve")])


class SimValve(SimEntity, ValveEntity):
    _attr_reports_position = False
    _attr_supported_features = ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE

    def load(self, i):
        self._attr_device_class = ValveDeviceClass(self.d.get("dc", "water"))
        self._attr_is_closed = not i.get("open", False)

    async def async_open_valve(self):
        self._attr_is_closed = False; self.push()

    async def async_close_valve(self):
        self._attr_is_closed = True; self.push()
