"""Vacuum entity with control, room cleaning and remote control."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.vacuum import Segment, StateVacuumEntity, VacuumActivity, VacuumEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CAL_ACTIONS,
    DOMAIN,
    SERVICE_CALIBRATE_MAP,
    SERVICE_CLEAN_ROOMS,
    SERVICE_MAP_ROOM,
    SERVICE_MEASURE_POSITION,
    SERVICE_REMOTE_CONTROL,
)
from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity
from .parsing import DIRECTIONS, FAN_SPEED, RUN_STATE, error_key, is_error, is_remote, status_key

ACTIVITY = {
    0: VacuumActivity.IDLE, 1: VacuumActivity.IDLE, 2: VacuumActivity.PAUSED,
    3: VacuumActivity.CLEANING, 4: VacuumActivity.RETURNING, 5: VacuumActivity.DOCKED,
    6: VacuumActivity.CLEANING, 7: VacuumActivity.CLEANING,
}
REMOTE_COMMANDS = [*DIRECTIONS, "stop", "exit"]


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ViomiVacuum(entry.runtime_data)])
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_CLEAN_ROOMS,
        {vol.Required("rooms"): vol.All(cv.ensure_list, [cv.string])},
        "async_clean_rooms",
    )
    platform.async_register_entity_service(
        SERVICE_REMOTE_CONTROL,
        {vol.Required("direction"): vol.In(REMOTE_COMMANDS)},
        "async_remote_control",
    )
    platform.async_register_entity_service(SERVICE_MEASURE_POSITION, None, "async_measure_position")
    platform.async_register_entity_service(
        SERVICE_MAP_ROOM,
        {
            vol.Required("x"): vol.Coerce(float),
            vol.Required("y"): vol.Coerce(float),
            vol.Optional("room"): vol.Any(None, cv.string),
        },
        "async_map_room",
    )
    platform.async_register_entity_service(
        SERVICE_CALIBRATE_MAP,
        {
            vol.Required("action"): vol.In(CAL_ACTIONS),
            vol.Optional("x"): vol.Coerce(float),
            vol.Optional("y"): vol.Coerce(float),
            vol.Optional("index"): vol.Coerce(int),
        },
        "async_calibrate_map",
    )


class ViomiVacuum(ViomiEntity, StateVacuumEntity):
    _attr_name = None
    _attr_translation_key = "vacuum"
    _attr_fan_speed_list = list(FAN_SPEED.values())
    _attr_supported_features = (
        VacuumEntityFeature.STATE | VacuumEntityFeature.START | VacuumEntityFeature.PAUSE
        | VacuumEntityFeature.STOP | VacuumEntityFeature.RETURN_HOME | VacuumEntityFeature.FAN_SPEED
        | VacuumEntityFeature.LOCATE | VacuumEntityFeature.SEND_COMMAND | VacuumEntityFeature.CLEAN_AREA
    )
    _unrecorded_attributes = frozenset({"position", "rooms", "map_id", "run_state_code", "err_state_code", "auto_return_at", "connection_outages_today"})

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        super().__init__(coordinator, "vacuum")
        self._segments_issue_for: list[tuple[str, str]] | None = None

    # -- Area cleaning (vacuum.clean_area, HA areas -> rooms of the robot) -------
    def _segments(self) -> list[Segment]:
        return [Segment(id=str(rid), name=name) for rid, name in self.coordinator.data.rooms.items()]

    async def async_get_segments(self) -> list[Segment]:
        """Called when mapping: read the room list fresh from the robot."""
        await self.coordinator.async_fetch_rooms()
        return self._segments()

    async def async_clean_segments(self, segment_ids: list[str], **kwargs: Any) -> None:
        await self.coordinator.async_start([int(sid) for sid in segment_ids])

    @callback
    def _handle_coordinator_update(self) -> None:
        self._check_segments_changed()
        super()._handle_coordinator_update()

    @callback
    def _check_segments_changed(self) -> None:
        """Rooms changed in the app -> repair issue to redo the mapping."""
        current = sorted((s.id, s.name) for s in self._segments())
        last = self.last_seen_segments
        if not current or last is None:
            return
        if sorted((s.id, s.name) for s in last) != current and self._segments_issue_for != current:
            self._segments_issue_for = current
            self.async_create_segments_issue()

    @property
    def activity(self) -> VacuumActivity | None:
        props = self.props
        if is_error(props.get("err_state")):
            return VacuumActivity.ERROR
        if is_remote(props):
            return VacuumActivity.IDLE
        return ACTIVITY.get(props.get("run_state"))

    @property
    def fan_speed(self) -> str | None:
        return FAN_SPEED.get(self.props.get("suction_grade"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        props = data.props
        attrs: dict[str, Any] = {
            "status": status_key(props),
            "error": error_key(props.get("err_state")),
            "run_state_code": props.get("run_state"),
            "run_state_name": RUN_STATE.get(props.get("run_state"), "unknown"),
            "err_state_code": props.get("err_state"),
            "rooms": {str(k): v for k, v in data.rooms.items()},
            "map_id": data.map_id,
            "auto_return_at": self.coordinator.auto_return_at.isoformat() if self.coordinator.auto_return_at else None,
            "connection_outages_today": self.coordinator.outages_today,
        }
        if data.position:
            x, y, phi = data.position
            attrs["position"] = {"x": round(x, 3), "y": round(y, 3), "phi": round(phi, 3)}
        return attrs

    async def async_start(self) -> None:
        await self.coordinator.async_start()

    async def async_pause(self) -> None:
        await self.coordinator.async_pause()

    async def async_stop(self, **kwargs: Any) -> None:
        await self.coordinator.async_stop()

    async def async_return_to_base(self, **kwargs: Any) -> None:
        await self.coordinator.async_return_home()

    async def async_locate(self, **kwargs: Any) -> None:
        await self.coordinator.async_locate()

    async def async_set_fan_speed(self, fan_speed: str, **kwargs: Any) -> None:
        await self.coordinator.async_set_fan_speed(fan_speed)

    async def async_send_command(self, command: str, params: dict | list | None = None, **kwargs: Any) -> None:
        await self.coordinator.async_command(command, params if isinstance(params, list) else [])

    async def async_clean_rooms(self, rooms: list[str]) -> None:
        known = self.coordinator.data.rooms
        by_name = {name.casefold(): rid for rid, name in known.items()}
        ids: list[int] = []
        for room in rooms:
            key = str(room).strip()
            if key.isdigit() and int(key) in known:
                ids.append(int(key))
            elif key.casefold() in by_name:
                ids.append(by_name[key.casefold()])
            else:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="unknown_room",
                    translation_placeholders={"room": key})
        await self.coordinator.async_start(list(dict.fromkeys(ids)))

    async def async_remote_control(self, direction: str) -> None:
        await self.coordinator.async_remote(direction)

    async def async_map_room(self, x: float, y: float, room: str | None = None) -> None:
        await self.coordinator.async_map_room(x, y, room)

    async def async_measure_position(self) -> None:
        await self.coordinator.async_measure_position()

    async def async_calibrate_map(self, action: str, x: float | None = None, y: float | None = None,
                                  index: int | None = None) -> None:
        await self.coordinator.async_calibrate(action, x, y, index)
