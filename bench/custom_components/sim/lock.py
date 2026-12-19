from homeassistant.components.lock import LockEntity
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimLock(d) for d in items(hass, "lock")])


class SimLock(SimEntity, LockEntity):
    def load(self, i):
        self._attr_is_locked = i.get("locked", True)

    async def async_lock(self, **kw):
        self._attr_is_locked = True; self.push()

    async def async_unlock(self, **kw):
        self._attr_is_locked = False; self.push()
