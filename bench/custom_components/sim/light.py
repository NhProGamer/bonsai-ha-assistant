from homeassistant.components.light import LightEntity, ColorMode, ATTR_BRIGHTNESS, ATTR_HS_COLOR, ATTR_COLOR_TEMP_KELVIN, ATTR_RGB_COLOR
from homeassistant.util import color as cu
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimLight(d) for d in items(hass, "light")])


class SimLight(SimEntity, LightEntity):
    def load(self, i):
        kind = self.d.get("kind", "dim")
        modes = {"onoff": {ColorMode.ONOFF}, "dim": {ColorMode.BRIGHTNESS},
                 "ct": {ColorMode.COLOR_TEMP}, "color": {ColorMode.HS, ColorMode.COLOR_TEMP}}[kind]
        self._attr_supported_color_modes = modes
        self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = 2200, 6500
        self._attr_color_mode = ColorMode.COLOR_TEMP if ColorMode.COLOR_TEMP in modes else next(iter(modes))
        self._attr_is_on = i.get("on", False)
        self._attr_brightness = round(i.get("bri", 100) * 2.55) if kind != "onoff" else None
        self._attr_hs_color = None
        self._attr_color_temp_kelvin = 3000 if ColorMode.COLOR_TEMP in modes else None

    async def async_turn_on(self, **kw):
        self._attr_is_on = True
        if ATTR_BRIGHTNESS in kw and self._attr_brightness is not None:
            self._attr_brightness = kw[ATTR_BRIGHTNESS]
        if ATTR_RGB_COLOR in kw and ColorMode.HS in self._attr_supported_color_modes:
            kw[ATTR_HS_COLOR] = cu.color_RGB_to_hs(*kw[ATTR_RGB_COLOR])
        if ATTR_HS_COLOR in kw and ColorMode.HS in self._attr_supported_color_modes:
            self._attr_hs_color = kw[ATTR_HS_COLOR]; self._attr_color_mode = ColorMode.HS
        if ATTR_COLOR_TEMP_KELVIN in kw and ColorMode.COLOR_TEMP in self._attr_supported_color_modes:
            self._attr_color_temp_kelvin = kw[ATTR_COLOR_TEMP_KELVIN]; self._attr_color_mode = ColorMode.COLOR_TEMP
            self._attr_hs_color = None
        self.push()

    async def async_turn_off(self, **kw):
        self._attr_is_on = False
        self.push()
