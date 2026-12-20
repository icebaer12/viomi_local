"""Select: cleaning mode, suction level, water level."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity
from .parsing import CLEAN_MODE, FAN_SPEED, WATER_GRADE


@dataclass(frozen=True, kw_only=True)
class ViomiSelectDescription(SelectEntityDescription):
    prop: str
    table: dict[int, str]
    set_fn: Callable[[ViomiCoordinator, str], Awaitable[None]]


SELECTS = (
    ViomiSelectDescription(key="clean_mode", translation_key="clean_mode", prop="is_mop", table=CLEAN_MODE,
                           options=list(CLEAN_MODE.values()), set_fn=lambda c, v: c.async_set_clean_mode(v)),
    ViomiSelectDescription(key="fan_speed", translation_key="fan_speed", prop="suction_grade", table=FAN_SPEED,
                           options=list(FAN_SPEED.values()), set_fn=lambda c, v: c.async_set_fan_speed(v)),
    ViomiSelectDescription(key="water_grade", translation_key="water_grade", prop="water_grade", table=WATER_GRADE,
                           options=list(WATER_GRADE.values()), set_fn=lambda c, v: c.async_set_water_grade(v)),
)


# one command at a time: the robot handles requests one by one
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(ViomiSelect(entry.runtime_data, d) for d in SELECTS)


class ViomiSelect(ViomiEntity, SelectEntity):
    entity_description: ViomiSelectDescription

    def __init__(self, coordinator: ViomiCoordinator, description: ViomiSelectDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def current_option(self) -> str | None:
        d = self.entity_description
        return d.table.get(self.props.get(d.prop))

    async def async_select_option(self, option: str) -> None:
        await self.entity_description.set_fn(self.coordinator, option)
