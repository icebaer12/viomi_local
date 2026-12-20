"""Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfArea, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity
from .parsing import BIN_TYPE, CONSUMABLE_INDEX, ERROR_OPTIONS, STATUS_OPTIONS, consumable_values, error_key, status_key


@dataclass(frozen=True, kw_only=True)
class ViomiSensorDescription(SensorEntityDescription):
    value_fn: Callable[[ViomiCoordinator], Any]
    attrs_fn: Callable[[ViomiCoordinator], dict[str, Any]] | None = None


def _cons(c: ViomiCoordinator, key: str) -> dict:
    return consumable_values(c.data.consumables_raw, c.lifetimes).get(key, {})


def _wear(key: str) -> ViomiSensorDescription:
    return ViomiSensorDescription(
        key=f"{key}_wear",
        translation_key=f"{key}_wear",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _cons(c, key).get("wear_percent"),
        attrs_fn=lambda c: {k: v for k, v in _cons(c, key).items() if k != "wear_percent"},
    )


def _hours(key: str) -> ViomiSensorDescription:
    return ViomiSensorDescription(
        key=f"{key}_hours",
        translation_key=f"{key}_hours",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda c: _cons(c, key).get("used_hours"),
    )


def _room_attrs(c: ViomiCoordinator) -> dict[str, Any]:
    cur = c.current_room
    return {"room_id": cur[0]} if cur else {}


SENSORS: tuple[ViomiSensorDescription, ...] = (
    ViomiSensorDescription(
        key="current_room",
        translation_key="current_room",
        value_fn=lambda c: c.current_room[1] if c.current_room else None,
        attrs_fn=_room_attrs,
    ),
    ViomiSensorDescription(
        key="battery",
        translation_key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.props.get("battary_life"),
    ),
    ViomiSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value_fn=lambda c: status_key(c.props),
        attrs_fn=lambda c: {"run_state_code": c.props.get("run_state"), "err_state_code": c.props.get("err_state")},
    ),
    ViomiSensorDescription(
        key="voice_status",
        translation_key="voice_status",
        device_class=SensorDeviceClass.ENUM,
        options=["on", "off", "muted_in_dock"],
        value_fn=lambda c: c.voice.status(),
        attrs_fn=lambda c: {"volume": c.persisted.voice_volume},
    ),
    ViomiSensorDescription(
        key="cleaned_area",
        translation_key="cleaned_area",
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: c.props.get("s_area"),
    ),
    ViomiSensorDescription(
        key="cleaning_time",
        translation_key="cleaning_time",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.props.get("s_time"),
    ),
    ViomiSensorDescription(
        key="cleanings_today",
        translation_key="cleanings_today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda c: c.tracker.cleanings_today(dt_util.now()),
        attrs_fn=lambda c: {"last_cleaning": c.persisted.last_cleaning, "minimum_minutes": c.tracker.min_minutes},
    ),
    ViomiSensorDescription(
        key="area_since_emptied",
        translation_key="area_since_emptied",
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda c: c.tracker.area_since_empty_live(),
        attrs_fn=lambda c: {
            "threshold_m2": c.tracker.bin_threshold,
            "threshold_dust_bin_m2": c.tracker.threshold_dust,
            "threshold_combo_bin_m2": c.tracker.threshold_combo,
            "until_last_cleaning_m2": c.persisted.area_since_empty,
        },
    ),
    ViomiSensorDescription(
        key="error",
        translation_key="error",
        device_class=SensorDeviceClass.ENUM,
        options=ERROR_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: error_key(c.props.get("err_state")),
        attrs_fn=lambda c: {"err_state_code": c.props.get("err_state")},
    ),
    ViomiSensorDescription(
        key="bin_type",
        translation_key="bin_type",
        device_class=SensorDeviceClass.ENUM,
        options=list(BIN_TYPE.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: BIN_TYPE.get(c.props.get("box_type")),
    ),
    *(_wear(k) for k in CONSUMABLE_INDEX),
    *(_hours(k) for k in CONSUMABLE_INDEX),
)


# data comes from the coordinator; no limit needed
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(ViomiSensor(entry.runtime_data, d) for d in SENSORS)


class ViomiSensor(ViomiEntity, SensorEntity):
    # times of day (cleaning start/end, do-not-disturb period) stay out of the recorder database
    _unrecorded_attributes = frozenset({"last_cleaning"})
    entity_description: ViomiSensorDescription

    def __init__(self, coordinator: ViomiCoordinator, description: ViomiSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator) if fn else None
