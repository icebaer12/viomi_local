"""Event "cleaning finished"."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_CLEANING_FINISHED
from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity


# data comes from the coordinator; no limit needed
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ViomiCleaningEvent(entry.runtime_data)])


class ViomiCleaningEvent(ViomiEntity, EventEntity):
    """Fired after every real cleaning (minimum duration, area > 0)."""

    # times of day (cleaning start/end, do-not-disturb period) stay out of the recorder database
    _unrecorded_attributes = frozenset({"started", "ended"})

    _attr_translation_key = "cleaning_finished"
    _attr_event_types = [EVENT_CLEANING_FINISHED]

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        super().__init__(coordinator, "cleaning_finished")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_session_listener(self._on_finished))

    @callback
    def _on_finished(self, data: dict) -> None:
        self._trigger_event(EVENT_CLEANING_FINISHED, data)
        self.async_write_ha_state()
