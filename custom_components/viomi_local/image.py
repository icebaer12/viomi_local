"""Map as image entity: app screenshot with trail and robot, or a map learned from the trails."""

from __future__ import annotations

import asyncio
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


# data comes from the coordinator; no limit needed
PARALLEL_UPDATES = 0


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
        "room_names", "zones_available", "targets",
    })

    def __init__(self, coordinator: ViomiCoordinator) -> None:
        ViomiEntity.__init__(self, coordinator, "map")
        ImageEntity.__init__(self, coordinator.hass)
        self._attr_image_last_updated = dt_util.utcnow()
        self._shown_version: tuple | None = None
        self._last_push = 0.0
        self._pending_cancel = None
        self._attrs: dict[str, Any] = {}
        self._attrs_key: tuple | None = None
        self._attrs_task: asyncio.Task | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # first attributes before the first state write, computed in the executor
        self._attrs_key, self._attrs = await self.hass.async_add_executor_job(self._build_in_executor)
        self.async_on_remove(self.coordinator.async_add_map_listener(self._map_changed))
        self.async_on_remove(self._cancel_pending)
        self.async_on_remove(self._cancel_attrs_task)

    @callback
    def _cancel_attrs_task(self) -> None:
        if self._attrs_task and not self._attrs_task.done():
            self._attrs_task.cancel()
        self._attrs_task = None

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
        self._schedule_attrs()
        key = self._key()
        if key != self._shown_version:
            self._shown_version = key
            self._attr_image_last_updated = dt_util.utcnow()
            self._last_push = self._attr_image_last_updated.timestamp()
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._schedule_attrs()
        if self._key() != self._shown_version and not self._pending_cancel:
            self._map_changed()
            return
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        c = self.coordinator
        start = time.perf_counter()
        png = await self.hass.async_add_executor_job(c.map.render, c.docked)
        if (took := time.perf_counter() - start) > 0.3:
            _LOGGER.debug("Map image rendered in %.2f s", took)
        return png

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Last computed attributes. Never computed in the event loop and never waits for the map lock."""
        return self._attrs

    def _attrs_key_now(self) -> tuple:
        c = self.coordinator
        names = tuple(sorted(c.data.rooms.items())) if c.data else ()
        return (c.map.version, c.docked, c.position_valid, c.measuring, names, c.targets_version)

    @callback
    def _schedule_attrs(self) -> None:
        """Recompute the attributes in the executor when the map state changed; write the state afterwards."""
        if self.hass is None or self._attrs_key == self._attrs_key_now():
            return
        if self._attrs_task and not self._attrs_task.done():
            return  # the running job checks again when it is done
        self._attrs_task = self.coordinator.config_entry.async_create_background_task(
            self.hass, self._async_update_attrs(), "viomi_local map attributes")

    async def _async_update_attrs(self) -> None:
        for _ in range(3):  # the map may change while computing; catch up a few times at most
            key, attrs = await self.hass.async_add_executor_job(self._build_in_executor)
            self._attrs_key, self._attrs = key, attrs
            if self.hass is None:
                return
            self.async_write_ha_state()
            if key == self._attrs_key_now():
                return

    def _build_in_executor(self) -> tuple[tuple, dict[str, Any]]:
        c = self.coordinator
        start = time.perf_counter()
        with c.map.lock:
            waited = time.perf_counter() - start
            key = self._attrs_key_now()
            names = dict(key[4])
            attrs = self._build_attributes(names)
        elapsed = time.perf_counter() - start
        if elapsed > 0.1:
            _LOGGER.debug("Map attributes took %.2f s (%.2f s waiting for the map)", elapsed, waited)
        return key, attrs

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
        attrs["zones_available"] = "calibration_points" in info  # metres <-> pixels known
        attrs["targets"] = self._targets_px(c)
        return attrs

    @staticmethod
    def _targets_px(c: ViomiCoordinator) -> list[dict[str, Any]]:
        """Saved zones and points in pixels of the current map image (for the Viomi Map card)."""
        out: list[dict[str, Any]] = []
        for t in list(c.persisted.targets):
            item: dict[str, Any] = {"id": t["id"], "name": t["name"], "kind": t["kind"]}
            if t["kind"] == "zone":
                polys = []
                for x1, y1, x2, y2, *_passes in t["zones"]:
                    px = c.map.m_to_px([(x1, y1), (x1, y2), (x2, y2), (x2, y1)])
                    if px:
                        polys.append([[round(a, 1), round(b, 1)] for a, b in px])
                # passes per zone (zones saved before 0.6.0b1: one value for all)
                passes = [int(z[4]) if len(z) == 5 else int(t.get("repeats", 1)) for z in t["zones"]]
                item.update(repeats=max(passes), zone_passes=passes, zones=polys,
                            zones_m=[[*z[:4], p] for z, p in zip(t["zones"], passes, strict=False)])
            else:
                px = c.map.m_to_px([tuple(t["point"])])
                item["point"] = [round(px[0][0], 1), round(px[0][1], 1)] if px else None
                item["point_m"] = t["point"]
            out.append(item)
        return out
