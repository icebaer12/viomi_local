"""Constants for Viomi Vacuum (Local)."""

from __future__ import annotations

DOMAIN = "viomi_local"
VERSION = "0.6.1b1"

# Models with the same miIO command set (python-miio "viomivacuum"). Verified = confirmed by a real installation;
# the others can be set up with a note and become verified after positive test reports.
VERIFIED_MODELS = ("viomi.vacuum.v8",)
UNTESTED_MODELS = ("viomi.vacuum.v6", "viomi.vacuum.v7", "viomi.vacuum.v10", "viomi.vacuum.v13")
SUPPORTED_MODELS = VERIFIED_MODELS + UNTESTED_MODELS
MODEL_NAMES = {
    "viomi.vacuum.v8": "Mi Robot Vacuum-Mop P (STYTJ02YM)",
    "viomi.vacuum.v7": "Mi Robot Vacuum-Mop P (STY02YM)",
    "viomi.vacuum.v6": "Viomi V2 (V-RVCLM21B)",
    "viomi.vacuum.v10": "Viomi vacuum (v10)",
    "viomi.vacuum.v13": "Viomi vacuum (v13)",
}
DEFAULT_NAME = "Viomi V8"


def default_name(model: str | None) -> str:
    """Device name for a new entry: "Viomi V8", "Viomi V7", ..."""
    suffix = (model or "").rsplit(".", 1)[-1]
    return f"Viomi {suffix.upper()}" if suffix.startswith("v") and suffix[1:].isdigit() else DEFAULT_NAME


# Options
# removed in 0.4.0 (fixed intervals); dropped from existing entries by the 1.2 migration
OBSOLETE_OPTIONS = ("scan_interval_active", "scan_interval_docked")
CONF_MIN_CLEANING_MIN = "min_cleaning_minutes"
CONF_BIN_THRESHOLD = "bin_threshold_m2"  # dust bin (box_type 1)
CONF_BIN_THRESHOLD_COMBO = "bin_threshold_combo_m2"  # combo bin (box_type 3), smaller dust compartment
CONF_LIFE_MAIN_BRUSH = "life_main_brush"
CONF_LIFE_SIDE_BRUSH = "life_side_brush"
CONF_LIFE_FILTER = "life_filter"
CONF_LIFE_MOP = "life_mop"
CONF_REMOTE_AUTO_RETURN = "remote_auto_return"
CONF_REMOTE_RETURN_DELAY = "remote_return_delay"
CONF_MUTE_DELAY = "mute_in_dock_delay"
CONF_CHARGE_WATCH = "dock_charge_watch"
DEFAULT_CHARGE_WATCH = True

SCAN_ACTIVE = 5  # s, cleaning/paused/returning/remote control (fixed, quality scale rule appropriate-polling)
SCAN_DOCKED = 30  # s, docked/idle
SCAN_BIN_WATCH = 5  # s, docked: bin full, water tank hint, or shortly after docking with area to empty
BIN_WATCH_AFTER_DOCK = 1800  # s after docking with faster polling (the bin is usually emptied then)
TOKEN_FAIL_AFTER = 600  # s of 'reachable but no answer' before asking for a new token
TOKEN_FAIL_AFTER_ACTIVE = 3 * 3600  # same, but the robot was last seen away from the dock (it may just hang)
TOKEN_FAIL_MIN_ATTEMPTS = 5
DEFAULT_MIN_CLEANING_MIN = 5
DEFAULT_BIN_THRESHOLD = 50.0
DEFAULT_BIN_THRESHOLD_COMBO = 30.0
DEFAULT_REMOTE_AUTO_RETURN = True
DEFAULT_REMOTE_RETURN_DELAY = 60  # s after the last joystick movement
DEFAULT_MUTE_DELAY = 15  # s after docking: the "charging" announcement may still play
DEFAULT_LIFETIMES = {"main_brush": 360, "side_brush": 180, "filter": 180, "mop": 180}
LIFETIME_OPTIONS = {
    "main_brush": CONF_LIFE_MAIN_BRUSH,
    "side_brush": CONF_LIFE_SIDE_BRUSH,
    "filter": CONF_LIFE_FILTER,
    "mop": CONF_LIFE_MOP,
}
MAX_BACKOFF = 300
TOLERATE_ACTIVE = 60  # s without an answer that count as a dropout while away from the dock (last values are kept)
TOLERATE_DOCKED = 300  # s in the dock: nothing changes there, Wi-Fi reconnects can take a few minutes
RETRY_INTERVAL = 10  # s until the next attempt during a dropout
UNKNOWN_STATE_HOLD = 60  # s an unknown run_state is bridged with the last known values

CONSUMABLES_EVERY = 600
ROOMS_EVERY = 6 * 3600
EXTRA_RETRY = 120  # s until the next attempt when one of these additional requests stays unanswered

# Map (stage 3)
POSITION_INTERVAL = 1.5  # s; the get_curpos buffer is cleared about every 10 s -> poll often enough
POSITION_INTERVAL_PAUSED = 10  # s while paused, once the position is known
MAP_REFRESH = 2  # s, the map image is served at most this often
MAP_SAVE_DELAY = 30  # s while driving; calibration is saved after 2 s
MEASURE_TIMEOUT = 75  # s for "measure position" (self-check takes ~10-15 s)
MAP_STORE_VERSION = 1
BACKGROUND_FILE = "background.png"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
CAL_ACTIONS = ["add_point", "undo", "redo", "remove_point", "reset", "set_dock", "clear_dock"]

# Control
COMMAND_TIMEOUT = 8.0  # some commands take several seconds to answer
START_VERIFY_SECONDS = 8
REMOTE_INTERVAL = 0.1  # s between set_direction calls
REMOTE_HEARTBEAT = 0.6  # s without a heartbeat from the card -> stop

EVENT_CLEANING_FINISHED = "cleaning_finished"
SERVICE_CLEAN_ROOMS = "clean_rooms"
SERVICE_REMOTE_CONTROL = "remote_control"
SERVICE_MEASURE_POSITION = "measure_position"
SERVICE_CALIBRATE_MAP = "calibrate_map"
SERVICE_MAP_ROOM = "map_room"
SERVICE_CLEAN_ZONE = "clean_zone"
SERVICE_CLEAN_SPOT_AT = "clean_spot_at"
SERVICE_SAVE_TARGET = "save_target"
SERVICE_DELETE_TARGET = "delete_target"

# Zone cleaning and "go to"
MAX_ZONES = 10  # rectangles per zone cleaning, repeats included
MAX_REPEATS = 3
MAX_TARGETS = 30  # saved zones and points
MIN_ZONE_SIDE = 0.6  # m (the trail stays ~15 cm inside: it shows the robot's centre)
TARGET_FACTOR = 1.0  # robot units per metre of get_curpos (to be confirmed on the robot)
COORD_ROBOT = "robot"  # metres in the robot's coordinate system (as reported by get_curpos)
COORD_MAP = "map"  # pixels of the map image (as used by the Viomi Map card)
COORD_MM = "robot_mm"  # millimetres in the robot's coordinate system (Xiaomi Vacuum Map Card export)

CARD_URL = "/viomi_local/viomi-cards.js"
