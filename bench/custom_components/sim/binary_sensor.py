from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimBin(d) for d in items(hass, "binary_sensor")])


class SimBin(SimEntity, BinarySensorEntity):
    def load(self, i):
        dc = self.d.get("dc")
        self._attr_device_class = BinarySensorDeviceClass(dc) if dc else None
        self._attr_is_on = i.get("on", False)
