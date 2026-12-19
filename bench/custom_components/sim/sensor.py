from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimSensor(d) for d in items(hass, "sensor")])


class SimSensor(SimEntity, SensorEntity):
    def load(self, i):
        dc = self.d.get("dc")
        self._attr_device_class = SensorDeviceClass(dc) if dc else None
        self._attr_native_unit_of_measurement = self.d.get("unit")
        self._attr_state_class = SensorStateClass.MEASUREMENT if self.d.get("unit") else None
        self._attr_native_value = i.get("value")
