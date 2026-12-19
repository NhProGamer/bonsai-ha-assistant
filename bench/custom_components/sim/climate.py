from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import UnitOfTemperature
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimClimate(d) for d in items(hass, "climate")])


class SimClimate(SimEntity, ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp, _attr_max_temp = 7, 30

    def load(self, i):
        self._attr_hvac_modes = [HVACMode(m) for m in self.d.get("modes", ["heat", "off"])]
        self._attr_supported_features = (ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON
                                         | ClimateEntityFeature.TURN_OFF)
        self._attr_hvac_mode = HVACMode(i.get("mode", "heat"))
        self._attr_target_temperature = i.get("target", 19)
        self._attr_current_temperature = i.get("current", 19)

    async def async_set_temperature(self, **kw):
        if "temperature" in kw:
            self._attr_target_temperature = kw["temperature"]
        if kw.get("hvac_mode"):
            self._attr_hvac_mode = HVACMode(kw["hvac_mode"])
        self.push()

    async def async_set_hvac_mode(self, hvac_mode):
        self._attr_hvac_mode = HVACMode(hvac_mode); self.push()

    async def async_turn_on(self):
        self._attr_hvac_mode = self._attr_hvac_modes[0]; self.push()

    async def async_turn_off(self):
        self._attr_hvac_mode = HVACMode.OFF; self.push()
