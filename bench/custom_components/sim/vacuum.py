from homeassistant.components.vacuum import StateVacuumEntity, VacuumEntityFeature as F, VacuumActivity as A
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimVac(d) for d in items(hass, "vacuum")])


class SimVac(SimEntity, StateVacuumEntity):
    _attr_supported_features = F.START | F.PAUSE | F.STOP | F.RETURN_HOME | F.STATE

    def load(self, i):
        self._attr_activity = A(i.get("state", "docked"))

    async def async_start(self):
        self._attr_activity = A.CLEANING; self.push()

    async def async_pause(self):
        self._attr_activity = A.PAUSED; self.push()

    async def async_stop(self, **kw):
        self._attr_activity = A.IDLE; self.push()

    async def async_return_to_base(self, **kw):
        self._attr_activity = A.DOCKED; self.push()
