from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect


def items(hass, domain):
    return [d for d in hass.data["sim"]["entities"] if d["domain"] == domain]


class SimEntity:
    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(self, d):
        self.d = d
        self._attr_unique_id = d["id"]
        self.entity_id = f'{d["domain"]}.{d["id"]}'
        self._attr_name = d["name"]
        self._attr_device_info = DeviceInfo(identifiers={("sim", d["id"])}, name=d["name"],
                                            manufacturer=d.get("brand", "Sim"), model=d.get("model"),
                                            suggested_area=d["area"])
        self._attr_available = not d.get("unavailable", False)
        self.load(d.get("init", {}))

    def load(self, init):
        pass

    async def async_added_to_hass(self):
        self.async_on_remove(async_dispatcher_connect(self.hass, "sim_reset", self._reset))

    @callback
    def _reset(self):
        self.load(self.d.get("init", {}))
        self.async_write_ha_state()

    def push(self):
        self.async_write_ha_state()
