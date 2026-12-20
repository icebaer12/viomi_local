"""Map as image entity: app screenshot with trail and robot, or a map learned from the trails."""

from __future__ import annotations

from datetime import datetime
import logging
import time
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import MAP_REFRESH
from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .entity import ViomiEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ViomiConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ViomiMapImage(entry.runtime_data)])


class ViomiMapImage(ViomiEntity, ImageEntity):
    _attr_translation_key = "map"
    _attr_content_type = "image/png"
    # calibration and position change all the time and do not belong in the database
    _unrecorded_attributes = frozenset({
        "calibration_points", "calibration", "dock_px", "robot_px", "vacuum_position", "position_valid",
        "measuring", "map_mode", "width", "height", "trail_points", "last_cleaning", "rooms", "regions",
        "room_names",
    })

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        ViomiEntity.__init__(self, coordinator, "map")
        ImageEntity.__init__(self, coordinator.hass)
        self._attr_image_last_updated = dt_util.utcnow()
        self._shown_version: tuple | None = None
        self._last_push = 0.0
        self._pending_cancel = None
        self._attrs: dict[str, Any] | None = None
        self._attrs_key: tuple | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_map_listener(self._map_changed))
        self.async_on_remove(self._cancel_pending)

    @callback
    def _cancel_pending(self) -> None:
        if self._pending_cancel:
            self._pending_cancel()
            self._pending_cancel = None

    def _key(self) -> tuple:
        return (self.coordinator.map.version, self.coordinator.docked)

    @callback
    def _map_changed(self) -> None:
        """Announce a new image at most every MAP_REFRESH seconds (position polling runs every 1.5 s)."""
        if self._pending_cancel or self.hass is None:
            return
        now = dt_util.utcnow().timestamp()
        wait = self._last_push + MAP_REFRESH - now
        if wait <= 0:
            self._push()
            return

        @callback
        def _later(_now: datetime) -> None:
            self._pending_cancel = None
            self._push()

        self._pending_cancel = async_call_later(self.hass, wait, _later)

    @callback
    def _push(self) -> None:
        key = self._key()
        if key != self._shown_version:
            self._shown_version = key
            self._attr_image_last_updated = dt_util.utcnow()
            self._last_push = self._attr_image_last_updated.timestamp()
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        if self._key() != self._shown_version and not self._pending_cancel:
            self._map_changed()
            return
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        c = self.coordinator
        return await self.hass.async_add_executor_job(c.map.render, c.docked)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Attributes, computed once per map state.

        The event loop never waits for the map lock: while an executor job holds it (e.g. preparing a
        new map image), the last attributes are kept and updated with the next state write.
        """
        c = self.coordinator
        names = dict(c.data.rooms) if c.data else {}
        key = (c.map.version, c.docked, c.position_valid, c.measuring, tuple(sorted(names.items())))
        if key == self._attrs_key and self._attrs is not None:
            return self._attrs
        if not c.map.lock.acquire(blocking=self._attrs is None):
            return self._attrs or {}
        try:
            start = time.perf_counter()
            attrs = self._build_attributes(names)
            elapsed = time.perf_counter() - start
        finally:
            c.map.lock.release()
        if elapsed > 0.1:
            _LOGGER.debug("Map attributes took %.2f s", elapsed)
        self._attrs, self._attrs_key = attrs, key
        return attrs

    def _build_attributes(self, names: dict[int, str]) -> dict[str, Any]:
        c = self.coordinator
        info = c.map.info(c.docked)
        attrs: dict[str, Any] = {
            "map_mode": info["mode"],
            "width": info["width"],
            "height": info["height"],
            "calibration": info["calibration"],
            "trail_points": info["trail_points"],
            "position_valid": c.position_valid,
            "measuring": c.measuring,
        }
        if "calibration_points" in info:  # for the Xiaomi Vacuum Map Card (calibration_source: camera: true)
            attrs["calibration_points"] = info["calibration_points"]
        for key in ("dock_px", "robot_px"):
            if key in info:
                attrs[key] = info[key]
        if c.map.position:
            x, y, phi = c.map.position
            attrs["vacuum_position"] = {"x": round(x * 1000), "y": round(y * 1000), "a": round(phi * 57.29578)}
        if c.map.last_meta:
            attrs["last_cleaning"] = c.map.last_meta
        regions, rooms = c.map.rooms_info(names)
        if regions:
            attrs["regions"] = regions  # room regions for the Viomi Map card (image pixels)
            attrs["room_names"] = {str(k): v for k, v in names.items()}
        if rooms:
            attrs["rooms"] = rooms  # for the Xiaomi Vacuum Map Card ("Generate rooms config"), millimetres
        return attrs
