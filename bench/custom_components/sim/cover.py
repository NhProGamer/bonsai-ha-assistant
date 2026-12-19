from homeassistant.components.cover import CoverEntity, CoverEntityFeature, CoverDeviceClass
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimCover(d) for d in items(hass, "cover")])


class SimCover(SimEntity, CoverEntity):
    def load(self, i):
        self._attr_device_class = CoverDeviceClass(self.d.get("dc", "shutter"))
        f = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
        self.haspos = self.d.get("kind", "pos") == "pos"
        if self.haspos:
            f |= CoverEntityFeature.SET_POSITION
        self._attr_supported_features = f
        self._p = i.get("pos", 100)

    @property
    def current_cover_position(self):
        return self._p if self.haspos else None

    @property
    def is_closed(self):
        return self._p == 0

    async def async_open_cover(self, **kw):
        self._p = 100; self.push()

    async def async_close_cover(self, **kw):
        self._p = 0; self.push()

    async def async_stop_cover(self, **kw):
        self.push()

    async def async_set_cover_position(self, position, **kw):
        self._p = position; self.push()
