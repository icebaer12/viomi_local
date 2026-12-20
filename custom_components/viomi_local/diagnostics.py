"""Diagnostics without personal data.

Diagnostics are often attached to public issues. They therefore contain no network data (IP, MAC,
Wi-Fi), no tokens or device/map IDs, no room names, no positions, coordinates or trails (they would
reveal the floor plan) and no times of day (they would reveal when nobody is at home). Only
allow-listed values are included, so new fields never leak by accident.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BIN_THRESHOLD, CONF_BIN_THRESHOLD_COMBO, CONF_CHARGE_WATCH, CONF_LIFE_FILTER,
    CONF_LIFE_MAIN_BRUSH, CONF_LIFE_MOP, CONF_LIFE_SIDE_BRUSH, CONF_MIN_CLEANING_MIN, CONF_MUTE_DELAY,
    CONF_REMOTE_AUTO_RETURN, CONF_REMOTE_RETURN_DELAY, VERIFIED_MODELS, VERSION,
)
from .coordinator import ViomiConfigEntry
from .parsing import consumable_values

# options: only these keys (thresholds, durations and switches); future options are not included
# until they are added here
OPTION_KEYS = (
    CONF_MIN_CLEANING_MIN, CONF_BIN_THRESHOLD, CONF_BIN_THRESHOLD_COMBO,
    CONF_LIFE_MAIN_BRUSH, CONF_LIFE_SIDE_BRUSH, CONF_LIFE_FILTER, CONF_LIFE_MOP, CONF_REMOTE_AUTO_RETURN,
    CONF_REMOTE_RETURN_DELAY, CONF_MUTE_DELAY, CONF_CHARGE_WATCH,
)

# miIO.info: only these keys (everything else may contain network data, account or device IDs)
DEVICE_KEYS = ("model", "fw_ver", "hw_ver")

# get_prop values that describe the device state; left out: order_time, start_time (times),
# zone_data (coordinates)
PROP_KEYS = (
    "battary_life", "box_type", "err_state", "has_map", "has_newmap", "hw_info", "is_charge",
    "is_mop", "is_work", "light_state", "mode", "mop_type", "remember_map", "repeat_state",
    "run_state", "s_area", "s_time", "suction_grade", "sw_info", "v_state", "water_grade",
)


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ViomiConfigEntry) -> dict[str, Any]:
    c = entry.runtime_data
    d = c.data
    info = c.info or {}
    props = d.props or {}
    p = c.persisted
    session = c.tracker.session
    now = dt_util.now()
    return {
        "integration_version": VERSION,
        "entry": {"configured": sorted(entry.data)},  # keys only: host and token are never included
        "options": {k: entry.options[k] for k in OPTION_KEYS if k in entry.options},
        "device": {k: info[k] for k in DEVICE_KEYS if k in info},
        "update_interval_s": c.update_interval.total_seconds() if c.update_interval else None,
        "props": {k: props[k] for k in PROP_KEYS if k in props},
        "props_present": {k: props.get(k) not in (None, "", 0, [], {}) for k in ("order_time", "start_time", "zone_data")},
        "dnd_enabled": bool(d.dnd[0]) if isinstance(d.dnd, list) and d.dnd else None,
        "consumables": consumable_values(d.consumables_raw, c.lifetimes),
        "rooms": {"count": len(d.rooms)},
        "map_id_present": d.map_id is not None,
        "position_available": d.position is not None,
        "persisted": {
            "cleanings_today": c.tracker.cleanings_today(now),  # 0 if the stored count is from an earlier day
            "area_since_empty": p.area_since_empty,
            "bin_full": p.bin_full,
            "mop_remove": p.mop_remove,
            "voice_on": p.voice_on,
            "voice_volume": p.voice_volume,
            "muted_by_us": p.muted_by_us,
            "mute_in_dock": p.mute_in_dock,
            "last_cleaning": _cleaning_summary(p.last_cleaning),
            # counts only: names and coordinates of saved zones/points describe the home
            "saved_zones": sum(1 for t in p.targets if t.get("kind") == "zone"),
            "saved_points": sum(1 for t in p.targets if t.get("kind") == "point"),
        },
        "model_verified": info.get("model") in VERIFIED_MODELS,
        "connection_outages_today": c.outages_today,
        "session": None if session is None else {
            "area_at_start": session.area_at_start, "saw_reset": session.saw_reset,
            "last_area": session.last_area, "real": session.is_real()},
        "map": _map_summary(c),
    }


def _cleaning_summary(meta: dict | None) -> dict | None:
    """Area and durations of a cleaning, without start and end times."""
    if not meta:
        return None
    return {k: meta[k] for k in ("area", "duration_min", "wall_minutes") if k in meta}


def _map_summary(c) -> dict[str, Any]:
    """Map state as counts and quality figures: no coordinates, room names, images or trails."""
    m = c.map
    with m.lock:
        info = m.info(c.docked)
        cal = info.get("calibration") or {}
        meta = m.background_meta or {}
        return {
            "mode": info.get("mode"),
            "background": bool(meta),
            "hide_grey": meta.get("hide_grey") if meta else None,
            "calibration": {
                "points": len(cal.get("points") or []),
                "redo": cal.get("redo", 0),
                "error_cm": cal.get("error_cm"),
                "residuals_cm": cal.get("residuals_cm"),
                "scale_px_per_m": cal.get("scale_px_per_m"),
                "rotation": cal.get("rotation"),
                "mirrored": cal.get("mirrored"),
            },
            "dock_set": m.dock_px is not None,
            "regions": len(m.regions.regions) if m.regions else 0,
            "rooms_assigned": len(m.room_points),
            "rooms_learned": len(m.room_learned),
            "trail_points": len(m.trail),
            "last_cleaning": {
                "points": len(m.last),
                **(_cleaning_summary(m.last_meta) or {}),
            },
        }
