"""Simulated house: entities defined in <config>/sim_house.json, instant state changes."""
import json
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.dispatcher import async_dispatcher_send

DOMAIN = "sim"
PLATFORMS = ["light", "switch", "fan", "cover", "climate", "lock", "media_player",
             "vacuum", "valve", "sensor", "binary_sensor"]


async def async_setup_entry(hass: HomeAssistant, entry):
    path = hass.config.path("sim_house.json")
    spec = await hass.async_add_executor_job(lambda: json.load(open(path)))
    hass.data[DOMAIN] = spec

    async def reset(call: ServiceCall):
        async_dispatcher_send(hass, "sim_reset")

    hass.services.async_register(DOMAIN, "reset", reset)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
