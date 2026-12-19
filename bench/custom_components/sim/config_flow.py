from homeassistant import config_entries


class SimFlow(config_entries.ConfigFlow, domain="sim"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id("sim")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title="Maison simulée", data={})
