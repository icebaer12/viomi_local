"""Raw data and commands of the viomi.vacuum.v8 (no Home Assistant dependency).

Mappings from python-miio, verified on the device (FW 3.5.3_0017).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .const import TARGET_FACTOR

PROPS = [
    "battary_life", "box_type", "err_state", "has_map", "has_newmap",
    "hw_info", "is_charge", "is_mop", "is_work", "light_state", "mode",
    "mop_type", "order_time", "remember_map", "repeat_state", "run_state",
    "s_area", "s_time", "start_time", "suction_grade", "sw_info", "v_state",
    "water_grade", "zone_data",
]

RUN_STATE = {
    -1: "unknown", 0: "idle_not_docked", 1: "idle", 2: "paused", 3: "cleaning",
    4: "returning", 5: "docked", 6: "vacuuming_and_mopping", 7: "mopping",
}
KNOWN_RUN_STATES = {0, 1, 2, 3, 4, 5, 6, 7}  # everything else (e.g. -1) appears now and then for a moment
CLEANING_RUN_STATES = {3, 6, 7}
ACTIVE_RUN_STATES = {2, 3, 4, 6, 7}  # fast polling
POSITION_RUN_STATES = {2, 3, 4, 6, 7}  # get_curpos returns points here (not during remote control)
SESSION_END_RUN_STATES = {0, 1, 5}
REMOTE_EDGE = 5  # field "mode" during remote control
ZONE_MODE = 3  # field "mode" during zone cleaning
POINT_MODE = 4  # field "mode" while driving to a point ("go to")

INFO_CODES = {
    0: "none", 2101: "low_battery_recharging", 2102: "returning", 2103: "charging",
    2104: "returning", 2105: "fully_charged", 2108: "returning_previous_location",
    2109: "repeat_cleaning", 2110: "self_check",
}
ERROR_CODES = {
    500: "radar_timeout", 501: "wheels_stuck", 502: "low_battery", 503: "dust_bin_missing",
    508: "uneven_ground", 509: "cliff_sensor_error", 510: "collision_sensor_error",
    511: "could_not_return_to_dock", 512: "could_not_return_to_dock", 513: "could_not_navigate",
    514: "vacuum_stuck", 515: "charging_error", 516: "mop_temperature_error",
    521: "water_tank_missing", 522: "mop_missing", 525: "insufficient_water", 527: "remove_mop",
    528: "dust_bin_missing", 529: "mop_and_water_tank_missing", 530: "mop_and_water_tank_missing",
    531: "water_tank_missing",
}
ERROR_OPTIONS = ["none", "unknown_error", *sorted(set(ERROR_CODES.values()))]
STATUS_OPTIONS = [
    "docked_charging", "docked_full", "docked", "cleaning", "self_check", "returning",
    "paused", "idle", "remote_control", "zone_cleaning", "spot_cleaning", "error", "unknown",
]

CLEAN_MODE = {0: "vacuum", 1: "vacuum_and_mop", 2: "mop"}  # field is_mop / command set_mop
FAN_SPEED = {0: "silent", 1: "standard", 2: "medium", 3: "turbo"}  # set_suction 0-3
WATER_GRADE = {11: "low", 12: "medium", 13: "high"}  # set_suction 11-13
BIN_TYPE = {0: "no_bin", 1: "vacuum", 2: "water", 3: "vacuum_and_water"}
WATER_BINS = {2, 3}
DIRECTIONS = {"forward": 1, "left": 2, "right": 3, "backward": 4}
DIRECTION_STOP = 5

CONSUMABLE_INDEX = {"main_brush": 0, "side_brush": 1, "filter": 2, "mop": 3}


def parse_token(raw: str) -> bytes:
    t = re.sub(r"[\s:\-]", "", raw.strip().strip("\"'"))
    if re.fullmatch(r"[0-9a-fA-F]{32}", t):
        return bytes.fromhex(t)
    if len(t) == 16:
        return t.encode("utf-8")
    raise ValueError("invalid_token")


def props_to_dict(values: list) -> dict:
    if not isinstance(values, list) or len(values) != len(PROPS):
        raise ValueError(f"unexpected get_prop answer with {len(values) if isinstance(values, list) else 0} value(s)")
    return dict(zip(PROPS, values))


def error_key(err_state) -> str:
    if err_state in ERROR_CODES:
        return ERROR_CODES[err_state]
    if err_state in INFO_CODES or err_state is None:
        return "none"
    return "unknown_error"


def is_error(err_state) -> bool:
    return error_key(err_state) != "none"


def is_remote(props: dict) -> bool:
    return props.get("mode") == REMOTE_EDGE and props.get("run_state") in CLEANING_RUN_STATES


def status_key(props: dict) -> str:
    run_state, err_state = props.get("run_state"), props.get("err_state")
    if is_error(err_state):
        return "error"
    if is_remote(props):
        return "remote_control"
    if run_state == 5:
        return {2103: "docked_charging", 2105: "docked_full"}.get(err_state, "docked")
    if run_state in CLEANING_RUN_STATES:
        if err_state == 2110:
            return "self_check"
        return {ZONE_MODE: "zone_cleaning", POINT_MODE: "spot_cleaning"}.get(props.get("mode"), "cleaning")
    if run_state == 4:
        return "returning"
    if run_state == 2:
        return "paused"
    if run_state in (0, 1):
        return "idle"
    return "unknown"


def edge(props: dict) -> int:
    """Edge mode for start/pause commands: only 0 or 2 are valid."""
    value = props.get("mode")
    return value if value in (0, 2) else 0


# Commands (method, parameters) -------------------------------------------------

def _target_run(props: dict, mode: int, run_states: set[int]) -> bool:
    return props.get("mode") == mode and props.get("run_state") in run_states


def _coord(value: float) -> float:
    return round(float(value) * TARGET_FACTOR, 2)


def cmd_start(props: dict, point: tuple[float, float] | None = None) -> tuple[str, list]:
    """Clean the whole home; resumes when paused (also a paused zone cleaning or "go to")."""
    if _target_run(props, ZONE_MODE, {2}):
        return "set_mode", [ZONE_MODE, 1]
    if _target_run(props, POINT_MODE, {2}) and point:
        return "set_pointclean", [1, _coord(point[0]), _coord(point[1])]
    return "set_mode_withroom", [edge(props), 1, 0]


def cmd_zones(zones: list[tuple[tuple[float, float, float, float], int]]) -> list[tuple[str, list]]:
    """Zone cleaning: (rectangle x1, y1, x2, y2 in metres, passes); a pass is the same rectangle once more."""
    entries: list[str] = []
    for (x1, y1, x2, y2), passes in zones:
        x0, xb = sorted((_coord(x1), _coord(x2)))
        y0, yb = sorted((_coord(y1), _coord(y2)))
        for _ in range(passes):
            corners = (x0, yb, x0, y0, xb, y0, xb, yb)
            entries.append("_".join(str(v) for v in (len(entries), 0, *corners)))
    return [("set_uploadmap", [1]), ("set_zone", [len(entries), *entries]), ("set_mode", [ZONE_MODE, 1])]


def cmd_clean_spot(x: float, y: float) -> list[tuple[str, list]]:
    """Drive to a point (metres) and clean there."""
    return [("set_uploadmap", [0]), ("set_pointclean", [1, _coord(x), _coord(y)])]


def cmd_clean_rooms(props: dict, room_ids: list[int]) -> tuple[str, list]:
    return "set_mode_withroom", [edge(props), 1, len(room_ids), *room_ids]


def cmd_pause(props: dict, point: tuple[float, float] | None = None) -> tuple[str, list]:
    if _target_run(props, ZONE_MODE, ACTIVE_RUN_STATES):
        return "set_mode", [ZONE_MODE, 3]
    if _target_run(props, POINT_MODE, ACTIVE_RUN_STATES):
        x, y = point or (0.0, 0.0)
        return "set_pointclean", [3, _coord(x), _coord(y)]
    return "set_mode_withroom", [edge(props), 2, 0]


def cmd_stop(props: dict) -> tuple[str, list]:
    if _target_run(props, ZONE_MODE, ACTIVE_RUN_STATES):
        return "set_mode", [ZONE_MODE, 0]
    if _target_run(props, POINT_MODE, ACTIVE_RUN_STATES):
        return "set_pointclean", [0, 0, 0]
    return "set_mode", [edge(props), 0]


CMD_HOME = ("set_charge", [1])
CMD_LOCATE = ("set_resetpos", [1])
CMD_EXIT_REMOTE = ("set_mode", [0])


def parse_positions(raw) -> list[tuple[float, float, float, int]]:
    if not isinstance(raw, list):
        return []
    out = []
    for i in range(0, len(raw) - len(raw) % 4, 4):
        x, y, phi, flag = raw[i:i + 4]
        try:
            out.append((float(x), float(y), float(phi), int(flag)))
        except (TypeError, ValueError):
            continue
    return out


def parse_rooms(schedules) -> tuple[dict[int, str], int | None]:
    """Room IDs from inactive 00:00 schedules (get_ordertime)."""
    rooms: dict[int, str] = {}
    map_id: int | None = None
    if not isinstance(schedules, list):
        return rooms, map_id
    for entry in schedules:
        f = str(entry).split("_")
        if len(f) < 12 or f[1] != "0" or f[3] != "0" or f[4] != "0":
            continue
        try:
            count = int(f[11])
        except ValueError:
            continue
        if count == 0:
            continue
        if f[10].isdigit() and f[10] != "0":
            map_id = int(f[10])
        ids: list[tuple[int, list[str]]] = []
        for part in f[12:]:
            if part.isdigit() and len(ids) < count:
                ids.append((int(part), []))
            elif ids:
                ids[-1][1].append(part)
        for rid, name_parts in ids:
            rooms[rid] = "_".join(name_parts) or f"Room {rid}"
    return dict(sorted(rooms.items())), map_id


def consumable_values(raw, lifetimes: dict[str, float]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    if not isinstance(raw, list):
        return out
    for key, idx in CONSUMABLE_INDEX.items():
        if idx >= len(raw) or not isinstance(raw[idx], (int, float)):
            continue
        used, life = float(raw[idx]), float(lifetimes[key])
        out[key] = {
            "used_hours": used,
            "recommended_hours": life,
            "remaining_hours": max(life - used, 0.0),
            "wear_percent": round(used / life * 100) if life else None,
        }
    return out


@dataclass
class ViomiState:
    props: dict = field(default_factory=dict)
    consumables_raw: list | None = None
    position: tuple[float, float, float] | None = None  # x, y (m), phi (rad)
    rooms: dict[int, str] = field(default_factory=dict)
    map_id: int | None = None
    dnd: list | None = None

    @property
    def run_state(self):
        return self.props.get("run_state")

    @property
    def err_state(self):
        return self.props.get("err_state")
