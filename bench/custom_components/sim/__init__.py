"""Simulated house: entities defined in <config>/sim_house.json, instant state changes."""
import json
from homeassistant.components.intent import TimerEventType, TimerInfo, async_register_timer_handler
from homeassistant.components.intent.timers import TIMER_DATA
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send

DOMAIN = "sim"
PLATFORMS = ["light", "switch", "fan", "cover", "climate", "lock", "media_player",
             "vacuum", "valve", "sensor", "binary_sensor"]


async def async_setup_entry(hass: HomeAssistant, entry):
    path = hass.config.path("sim_house.json")
    spec = await hass.async_add_executor_job(lambda: json.load(open(path)))
    hass.data[DOMAIN] = spec

    async def reset(call: ServiceCall):
        manager = hass.data.get(TIMER_DATA)
        for timer_id in list(manager.timers if manager else ()):
            await manager.async_cancel_timer(timer_id)
        async_dispatcher_send(hass, "sim_reset")

    hass.services.async_register(DOMAIN, "reset", reset)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_timer_satellites(hass, entry)
    return True


def _register_timer_satellites(hass: HomeAssistant, entry):
    """Voice satellites ring timers, like a Voice PE: Home Assistant then gives the LLM the timer tools.

    Active timers are published on sensor.sim_timers so the bench can check them."""
    timers: dict[str, dict] = {}

    def publish():
        hass.states.async_set("sensor.sim_timers", len(timers), {"timers": list(timers.values())})

    def handler(event: TimerEventType, timer: TimerInfo):
        if event in (TimerEventType.CANCELLED, TimerEventType.FINISHED):
            timers.pop(timer.id, None)
        else:
            timers[timer.id] = {"name": timer.name, "seconds": timer.seconds, "device_id": timer.device_id,
                                "active": timer.is_active}
        publish()

    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        if any(ident[0] == DOMAIN and ident[1].startswith("sat_") for ident in device.identifiers):
            entry.async_on_unload(async_register_timer_handler(hass, device.id, handler))
    publish()


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
