"""Binary sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity


@dataclass(frozen=True, kw_only=True)
class ViomiBinaryDescription(BinarySensorEntityDescription):
    is_on_fn: Callable[[ViomiCoordinator], bool | None]
    attrs_fn: Callable[[ViomiCoordinator], dict[str, Any]] | None = None


# robot is docked but not charging, or the battery drops (can be turned off in the settings)
DOCK_CHARGE = ViomiBinaryDescription(
    key="dock_not_charging", translation_key="dock_not_charging", device_class=BinarySensorDeviceClass.PROBLEM,
    is_on_fn=lambda c: c.charge_watch.problem, attrs_fn=lambda c: c.charge_watch.attributes())


BINARY_SENSORS = (
    # charging: only err_state 2103 is reliable (is_charge/is_work are not)
    ViomiBinaryDescription(key="charging", translation_key="charging", device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
                           is_on_fn=lambda c: c.props.get("err_state") == 2103),
    ViomiBinaryDescription(key="bin_full", translation_key="bin_full",
                           is_on_fn=lambda c: c.persisted.bin_full),
    ViomiBinaryDescription(key="mop_remove", translation_key="mop_remove",
                           is_on_fn=lambda c: c.persisted.mop_remove),
    ViomiBinaryDescription(key="mop_attached", translation_key="mop_attached",
                           entity_category=EntityCategory.DIAGNOSTIC,
                           is_on_fn=lambda c: c.props.get("mop_type") == 1),
)


# data comes from the coordinator; no limit needed
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    descriptions = list(BINARY_SENSORS)
    if c.charge_watch_enabled:
        descriptions.append(DOCK_CHARGE)
    else:  # turned off: remove the entity completely instead of leaving it unavailable
        reg = er.async_get(hass)
        if entity_id := reg.async_get_entity_id("binary_sensor", entry.domain, f"{entry.unique_id}_{DOCK_CHARGE.key}"):
            reg.async_remove(entity_id)
    async_add_entities(ViomiBinary(c, d) for d in descriptions)


class ViomiBinary(ViomiEntity, BinarySensorEntity):
    entity_description: ViomiBinaryDescription

    def __init__(self, coordinator: ViomiCoordinator, description: ViomiBinaryDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator) if fn else None
