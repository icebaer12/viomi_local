"""Voice volume."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity


# one command at a time: the robot handles requests one by one
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ViomiVolume(entry.runtime_data)])


class ViomiVolume(ViomiEntity, NumberEntity):
    """Remembered volume; kept while voice output is off or muted."""

    _attr_translation_key = "voice_volume"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1
    _attr_native_max_value = 10
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        super().__init__(coordinator, "voice_volume")

    @property
    def native_value(self) -> float:
        return self.coordinator.persisted.voice_volume

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_volume(int(value))
