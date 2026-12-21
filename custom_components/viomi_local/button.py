"""Buttons: locate, bin emptied, room cleaning per room, saved zones and points."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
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

    # one button per saved zone/point: created when saved in the card, removed when deleted
    registry = er.async_get(hass)
    prefix = f"{entry.unique_id}_target_"
    added: set[str] = set()

    @callback
    def _sync_targets() -> None:
        wanted = {t["id"]: t for t in c.persisted.targets}
        new = [ViomiTargetButton(c, t) for tid, t in wanted.items() if tid not in added]
        added.update(b.target_id for b in new)
        if new:
            async_add_entities(new)
        for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            uid = reg_entry.unique_id
            if reg_entry.domain == "button" and uid.startswith(prefix) and uid[len(prefix):] not in wanted:
                added.discard(uid[len(prefix):])
                registry.async_remove(reg_entry.entity_id)

    _sync_targets()
    entry.async_on_unload(c.async_add_target_listener(_sync_targets))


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


class ViomiTargetButton(ViomiEntity, ButtonEntity):
    """Saved zone ("Clean zone: …") or spot ("Clean spot: …")."""

    def __init__(self, coordinator: ViomiCoordinator, target: dict) -> None:
        super().__init__(coordinator, f"target_{target['id']}")
        self.target_id = target["id"]
        self._attr_translation_key = "clean_zone" if target["kind"] == "zone" else "clean_spot"
        self._attr_translation_placeholders = {"name": target["name"]}

    async def async_press(self) -> None:
        await self.coordinator.async_run_target(self.target_id)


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
