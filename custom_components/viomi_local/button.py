"""Buttons: locate, bin emptied, room cleaning per room."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity


# one command at a time: the robot handles requests one by one
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    entities: list[ButtonEntity] = [ViomiLocate(c), ViomiBinEmptied(c)]
    entities += [ViomiRoomButton(c, rid, name) for rid, name in c.data.rooms.items()]
    async_add_entities(entities)


class ViomiLocate(ViomiEntity, ButtonEntity):
    _attr_translation_key = "locate"

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        super().__init__(coordinator, "locate")

    async def async_press(self) -> None:
        await self.coordinator.async_locate()


class ViomiBinEmptied(ViomiEntity, ButtonEntity):
    _attr_translation_key = "bin_emptied"

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        super().__init__(coordinator, "bin_emptied")

    async def async_press(self) -> None:
        await self.coordinator.async_bin_emptied()


class ViomiRoomButton(ViomiEntity, ButtonEntity):
    """One button per room; disabled by default."""

    _attr_translation_key = "clean_room"
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: ViomiCoordinator, room_id: int, name: str) -> None:
        super().__init__(coordinator, f"clean_room_{room_id}")
        self._room_id = room_id
        self._attr_translation_placeholders = {"room": name}

    async def async_press(self) -> None:
        await self.coordinator.async_start([self._room_id])
