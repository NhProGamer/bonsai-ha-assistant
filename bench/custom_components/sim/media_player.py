from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature as F, MediaPlayerState as S, MediaPlayerDeviceClass
from homeassistant.components.media_player import BrowseMedia, SearchMedia, MediaClass
from .base import SimEntity, items


async def async_setup_entry(hass, entry, add):
    add([SimMedia(d) for d in items(hass, "media_player")])


class SimMedia(SimEntity, MediaPlayerEntity):
    def load(self, i):
        self._attr_device_class = MediaPlayerDeviceClass(self.d.get("dc", "speaker"))
        self._attr_supported_features = (F.TURN_ON | F.TURN_OFF | F.PLAY | F.PAUSE | F.STOP | F.VOLUME_SET
                                         | F.VOLUME_STEP | F.VOLUME_MUTE | F.NEXT_TRACK | F.PREVIOUS_TRACK
                                         | F.SELECT_SOURCE | F.PLAY_MEDIA | F.SEARCH_MEDIA)
        self._attr_state = S(i.get("state", "playing"))
        self._attr_volume_level = i.get("vol", 0.3)
        self._attr_is_volume_muted = False
        self._attr_media_title = i.get("title")
        self._attr_media_artist = i.get("artist")
        self._attr_source_list = self.d.get("sources")
        self._attr_source = (self.d.get("sources") or [None])[0]
        self.track = 0

    async def async_turn_on(self):
        self._attr_state = S.ON; self.push()

    async def async_turn_off(self):
        self._attr_state = S.OFF; self.push()

    async def async_media_play(self):
        self._attr_state = S.PLAYING; self.push()

    async def async_media_pause(self):
        self._attr_state = S.PAUSED; self.push()

    async def async_media_stop(self):
        self._attr_state = S.IDLE; self.push()

    async def async_set_volume_level(self, volume):
        self._attr_volume_level = round(volume, 2); self.push()

    async def async_mute_volume(self, mute):
        self._attr_is_volume_muted = mute; self.push()

    async def async_media_next_track(self):
        self.track += 1; self._attr_media_title = f"Piste {self.track}"; self.push()

    async def async_media_previous_track(self):
        self.track -= 1; self._attr_media_title = f"Piste {self.track}"; self.push()

    async def async_select_source(self, source):
        self._attr_source = source; self.push()

    async def async_play_media(self, media_type, media_id, **kw):
        self._attr_state = S.PLAYING; self._attr_media_title = str(media_id); self.push()

    async def async_search_media(self, query):
        q = query.search_query
        return SearchMedia(result=[BrowseMedia(media_class=MediaClass.PLAYLIST, media_content_id=f"sim://{q}",
                                               media_content_type="playlist", title=q.title(), can_play=True, can_expand=False)])
