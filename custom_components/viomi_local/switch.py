"""Switches: repeat cleaning, do not disturb, voice output, mute when docked."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity


def _dnd_attrs(c: ViomiCoordinator) -> dict[str, Any]:
    d = c.data.dnd
    if isinstance(d, list) and len(d) == 5:
        return {"start": f"{d[1]:02d}:{d[2]:02d}", "end": f"{d[3]:02d}:{d[4]:02d}"}
    return {}


@dataclass(frozen=True, kw_only=True)
class ViomiSwitchDescription(SwitchEntityDescription):
    is_on_fn: Callable[[ViomiCoordinator], bool | None]
    set_fn: Callable[[ViomiCoordinator, bool], Awaitable[None]]
    attrs_fn: Callable[[ViomiCoordinator], dict[str, Any]] | None = None


SWITCHES = (
    ViomiSwitchDescription(key="repeat_cleaning", translation_key="repeat_cleaning",
                           entity_category=EntityCategory.CONFIG,
                           is_on_fn=lambda c: c.props.get("repeat_state") == 1,
                           set_fn=lambda c, on: c.async_set_repeat(on)),
    ViomiSwitchDescription(key="do_not_disturb", translation_key="do_not_disturb",
                           entity_category=EntityCategory.CONFIG,
                           is_on_fn=lambda c: (c.data.dnd[0] == 1) if isinstance(c.data.dnd, list) and c.data.dnd else None,
                           set_fn=lambda c, on: c.async_set_dnd(on), attrs_fn=_dnd_attrs),
    ViomiSwitchDescription(key="voice", translation_key="voice", entity_category=EntityCategory.CONFIG,
                           is_on_fn=lambda c: c.persisted.voice_on,
                           set_fn=lambda c, on: c.async_set_voice(on),
                           attrs_fn=lambda c: {"muted_in_dock": c.persisted.muted_by_us}),
    ViomiSwitchDescription(key="mute_in_dock", translation_key="mute_in_dock", entity_category=EntityCategory.CONFIG,
                           is_on_fn=lambda c: c.persisted.mute_in_dock,
                           set_fn=lambda c, on: c.async_set_mute_in_dock(on)),
)


# one command at a time: the robot handles requests one by one
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(ViomiSwitch(entry.runtime_data, d) for d in SWITCHES)


class ViomiSwitch(ViomiEntity, SwitchEntity):
    # times of day (cleaning start/end, do-not-disturb period) stay out of the recorder database
    _unrecorded_attributes = frozenset({"start", "end"})
    entity_description: ViomiSwitchDescription

    def __init__(self, coordinator: ViomiCoordinator, description: ViomiSwitchDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator) if fn else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.entity_description.set_fn(self.coordinator, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.entity_description.set_fn(self.coordinator, False)
