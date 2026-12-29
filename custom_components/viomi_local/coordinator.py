"""Data polling and control for Viomi Vacuum (Local)."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import math
import secrets
import shutil
import time
from typing import Any
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    COMMAND_TIMEOUT,
    CONF_BIN_THRESHOLD,
    CONF_BIN_THRESHOLD_COMBO,
    CONF_MIN_CLEANING_MIN,
    CONF_REMOTE_AUTO_RETURN,
    CONF_REMOTE_RETURN_DELAY,
    CONF_CHARGE_WATCH,
    CONF_MUTE_DELAY,
    DEFAULT_CHARGE_WATCH,
    CONSUMABLES_EVERY,
    EXTRA_RETRY,
    DEFAULT_BIN_THRESHOLD,
    DEFAULT_BIN_THRESHOLD_COMBO,
    DEFAULT_LIFETIMES,
    DEFAULT_MIN_CLEANING_MIN,
    DEFAULT_REMOTE_AUTO_RETURN,
    DEFAULT_REMOTE_RETURN_DELAY,
    DEFAULT_MUTE_DELAY,
    BACKGROUND_FILE,
    DOMAIN,
    LIFETIME_OPTIONS,
    MAP_SAVE_DELAY,
    MAP_STORE_VERSION,
    MAX_BACKOFF,
    MAX_UPLOAD_BYTES,
    MEASURE_TIMEOUT,
    POSITION_INTERVAL,
    POSITION_INTERVAL_PAUSED,
    RETRY_INTERVAL,
    TOLERATE_ACTIVE,
    TOLERATE_DOCKED,
    REMOTE_HEARTBEAT,
    REMOTE_INTERVAL,
    ROOMS_EVERY,
    SCAN_ACTIVE,
    SCAN_BIN_WATCH,
    SCAN_DOCKED,
    BIN_WATCH_AFTER_DOCK,
    TOKEN_FAIL_AFTER,
    TOKEN_FAIL_AFTER_ACTIVE,
    TOKEN_FAIL_MIN_ATTEMPTS,
    START_VERIFY_SECONDS,
    UNKNOWN_STATE_HOLD,
    COORD_MAP,
    COORD_MM,
    COORD_ROBOT,
    MAX_REPEATS,
    MAX_TARGETS,
    MAX_ZONES,
    MIN_ZONE_SIDE,
)
from .logic import ChargeWatch, Persisted, Tracker, Voice
from .mapping import MapData, load_background, prepare_view, segment_rooms, spin_spot
from .miio import MiioClient, MiioDeviceError, MiioError, MiioNoReply, MiioTokenError
from .parsing import (
    ACTIVE_RUN_STATES,
    CLEANING_RUN_STATES,
    CMD_EXIT_REMOTE,
    CMD_HOME,
    CMD_LOCATE,
    DIRECTION_STOP,
    DIRECTIONS,
    FAN_SPEED,
    KNOWN_RUN_STATES,
    POSITION_RUN_STATES,
    PROPS,
    WATER_BINS,
    WATER_GRADE,
    CLEAN_MODE,
    ViomiState,
    cmd_clean_rooms,
    cmd_clean_spot,
    cmd_pause,
    cmd_zones,
    cmd_start,
    cmd_stop,
    error_key,
    is_error,
    is_remote,
    parse_positions,
    parse_rooms,
    props_to_dict,
)

_LOGGER = logging.getLogger(__name__)
STORE_VERSION = 1

type ViomiConfigEntry = ConfigEntry[ViomiCoordinator]


@callback
def async_close_reauth(hass: HomeAssistant, entry: ViomiConfigEntry) -> None:
    """The stored token works: withdraw an open request for a new one (HA removes the repair with it)."""
    for flow in list(entry.async_get_active_flows(hass, {SOURCE_REAUTH})):
        _LOGGER.info("The robot answers again with the stored token, no new token needed")
        hass.config_entries.flow.async_abort(flow["flow_id"])


# requests in addition to the status: (method, seconds between two requests)
EXTRA_REQUESTS = (
    ("get_consumables", CONSUMABLES_EVERY),
    ("get_notdisturb", CONSUMABLES_EVERY),
    ("get_ordertime", ROOMS_EVERY),
)

SPOT_CHECK = 0.3  # m around a spot that must touch a room (the robot cleans ~1.5 x 1.5 m)

# settings the robot may reset with set_uploadmap (zone and spot cleaning) and the command that sets them
RESTORE_AFTER_UPLOADMAP = (
    ("suction_grade", "set_suction"),
    ("water_grade", "set_suction"),
    ("is_mop", "set_mop"),
    ("repeat_state", "set_repeat"),
)


class ViomiCoordinator(DataUpdateCoordinator[ViomiState]):
    config_entry: ViomiConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ViomiConfigEntry, info: dict) -> None:
        opts = entry.options
        self.scan_active = SCAN_ACTIVE
        self.scan_docked = SCAN_DOCKED
        self.remote_auto_return = bool(opts.get(CONF_REMOTE_AUTO_RETURN, DEFAULT_REMOTE_AUTO_RETURN))
        self.remote_return_delay = int(opts.get(CONF_REMOTE_RETURN_DELAY, DEFAULT_REMOTE_RETURN_DELAY))
        self.lifetimes = {k: float(opts.get(o, DEFAULT_LIFETIMES[k])) for k, o in LIFETIME_OPTIONS.items()}
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=self.scan_docked))
        self.client = MiioClient(entry.data[CONF_HOST], bytes.fromhex(entry.data[CONF_TOKEN]))
        self.info = info
        self._state = ViomiState()
        self._store: Store[dict] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.persisted = Persisted()
        self.tracker = Tracker(self.persisted,
                               float(opts.get(CONF_MIN_CLEANING_MIN, DEFAULT_MIN_CLEANING_MIN)),
                               float(opts.get(CONF_BIN_THRESHOLD, DEFAULT_BIN_THRESHOLD)),
                               float(opts.get(CONF_BIN_THRESHOLD_COMBO, DEFAULT_BIN_THRESHOLD_COMBO)))
        self.voice = Voice(self.persisted, float(opts.get(CONF_MUTE_DELAY, DEFAULT_MUTE_DELAY)))
        self.charge_watch_enabled = bool(opts.get(CONF_CHARGE_WATCH, DEFAULT_CHARGE_WATCH))
        self.charge_watch = ChargeWatch()
        self.map = MapData()
        self._map_store: Store[dict] = Store(hass, MAP_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.map")
        self._map_listeners: list[Callable[[], None]] = []
        self._map_save_cancel: Callable[[], None] | None = None
        self._pos_task: asyncio.Task | None = None
        self.position_valid = False  # position is valid for calibration: the robot stands still while paused
        self.cal_position: tuple[float, float] | None = None  # position for the next calibration point (m)
        self._consumed_pos: tuple[float, float] | None = None  # already used as a calibration point
        self.measuring = False
        self._prev_rs: int | None = None
        self._learn_undock = False
        self._start_rooms: tuple[float, list[int]] = (0.0, [])  # last started room cleaning
        self._session_rooms: list[int] = []
        self._extra_due: dict[str, float] = {}  # method -> monotonic, next additional request
        self._unknown_since: float | None = None  # monotonic, first poll with an unknown run_state
        self._failures = 0
        self._fail_since: float | None = None  # monotonic, first failed attempt of the current series
        self._token_suspect_since: float | None = None  # reachable but no answer (wrong token?) since
        self._token_suspect_count = 0
        self._token_refuted = False  # an answer did not match the token (stronger hint than silence)
        self._token_replies = 0  # verified answers seen when the suspicion was last checked
        self._docked_at: float | None = None  # monotonic, when the robot docked (None: unknown or not docked)
        self._dock_prev_rs: int | None = None
        self.outages_today = 0  # dropouts since midnight (diagnostics)
        self._outage_day = None
        self._session_listeners: list[Callable[[dict], None]] = []
        self._remote_dir: int | None = None
        self._remote_beat = 0.0
        self._remote_task: asyncio.Task | None = None
        self._remote_until = 0.0
        self._voice_busy = False
        self._return_cancel: Callable[[], None] | None = None
        self.auto_return_at = None  # time of the automatic return after remote control
        self._target_listeners: list[Callable[[], None]] = []
        self.targets_version = 0

    # -- Start/stop ---------------------------------------------------------------
    async def async_setup(self) -> None:
        data = await self._store.async_load()
        loaded = Persisted.from_dict(data)
        for key, value in loaded.to_dict().items():
            setattr(self.persisted, key, value)
        map_data = await self._map_store.async_load()
        self.map = await self.hass.async_add_executor_job(MapData.from_dict, map_data)
        if self.map.background_meta:
            # the map image is prepared after the setup so that Home Assistant does not wait for it
            self.config_entry.async_create_background_task(
                self.hass, self._async_load_background(), "viomi_local map image")
        self.config_entry.async_on_unload(
            async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=5)
        )

    async def _async_load_background(self) -> None:
        stored = self.map.background_meta
        if not stored:
            return
        start = time.monotonic()
        try:
            img, regions = await self.hass.async_add_executor_job(self._load_background_file, stored)
            meta = stored
        except (OSError, ValueError) as err:
            # no str(err): it may contain the full path of the configuration folder
            _LOGGER.warning("Could not load the map image (%s), please upload it again",
                            getattr(err, "strerror", None) or type(err).__name__)
            img, meta, regions = None, None, None
        if self.map.background_meta is not stored:
            return  # replaced or removed in the meantime (options)
        self.map.set_background(img, meta, keep_calibration=img is not None, regions=regions)
        _LOGGER.debug("Map image loaded in %.2f s", time.monotonic() - start)
        self._map_changed()

    @callback
    def _midnight(self, _now) -> None:
        self.async_update_listeners()

    def _save(self) -> None:
        self._store.async_delay_save(self.persisted.to_dict, 2)

    async def async_shutdown(self) -> None:
        self._cancel_auto_return()
        await super().async_shutdown()
        if self._remote_task:
            self._remote_task.cancel()
        if self._pos_task:
            self._pos_task.cancel()
        if self._map_save_cancel:
            self._map_save_cancel()
            self._map_save_cancel = None
        await self._store.async_save(self.persisted.to_dict())
        await self._async_save_map()
        await self.hass.async_add_executor_job(self.client.close)

    @callback
    def async_add_session_listener(self, listener: Callable[[dict], None]) -> Callable[[], None]:
        self._session_listeners.append(listener)
        return lambda: self._session_listeners.remove(listener)

    # -- Polling (executor) ------------------------------------------------------------
    def _fetch(self) -> ViomiState:
        s = self._state
        s.props = self._bridge_unknown_state(props_to_dict(self.client.send("get_prop", PROPS)))
        # the longest due first: one that is never answered must not keep the others from being asked
        for method, every in sorted(EXTRA_REQUESTS, key=lambda r: self._extra_due.get(r[0], 0.0)):
            now = time.monotonic()
            if now < self._extra_due.get(method, now):
                continue
            try:
                self._apply_extra(s, method, self.client.send(method, []))
            except MiioDeviceError as err:
                _LOGGER.debug("%s not available: %s", method, err)
            except (MiioError, ValueError) as err:
                # the status is valid: keep the old values and do not let the poll fail; the other
                # additional requests follow with the next poll
                _LOGGER.debug("%s without a usable answer (%s), next attempt in %s s", method, err, EXTRA_RETRY)
                self._extra_due[method] = time.monotonic() + EXTRA_RETRY
                break
            self._extra_due[method] = now + every
        return s

    @staticmethod
    def _apply_extra(s: ViomiState, method: str, answer) -> None:
        if method == "get_consumables":
            s.consumables_raw = answer
        elif method == "get_notdisturb":
            s.dnd = answer
        else:
            rooms, map_id = parse_rooms(answer)
            if rooms:
                s.rooms, s.map_id = rooms, map_id

    def _bridge_unknown_state(self, props: dict) -> dict:
        """Now and then the robot reports an unknown run_state for a moment: keep the last values meanwhile."""
        if props.get("run_state") in KNOWN_RUN_STATES:
            self._unknown_since = None
            return props
        now = time.monotonic()
        if self._unknown_since is None:
            self._unknown_since = now
        if self._state.props.get("run_state") not in KNOWN_RUN_STATES or now - self._unknown_since >= UNKNOWN_STATE_HOLD:
            return props
        _LOGGER.debug("Unknown run_state %s (err_state %s, mode %s, box_type %s), keeping the last values",
                      *(props.get(k) for k in ("run_state", "err_state", "mode", "box_type")))
        return self._state.props

    async def _async_update_data(self) -> ViomiState:
        if time.monotonic() < self._remote_until:
            return self._state  # remote control takes precedence over polling
        try:
            state = await self.hass.async_add_executor_job(self._fetch)
        except (MiioError, ValueError, OSError) as err:
            now = time.monotonic()
            self._check_token(err, now)
            self._failures += 1
            if self._fail_since is None:
                self._fail_since = now
                self._count_outage()
            docked = self.data is not None and self.data.run_state == 5
            limit = TOLERATE_DOCKED if docked else TOLERATE_ACTIVE
            if self.data is not None and now - self._fail_since < limit:
                # dropout (e.g. Wi-Fi reconnect): keep last values, no error in the log
                _LOGGER.debug("No answer for %.0f s (tolerated up to %s s%s), keeping last values: %s",
                              now - self._fail_since, limit, " in the dock" if docked else "", err)
                self.update_interval = timedelta(seconds=RETRY_INTERVAL)
                return self.data
            backoff = min(self.scan_docked * 2, MAX_BACKOFF) if self._failures < 20 else MAX_BACKOFF
            self.update_interval = timedelta(seconds=backoff)
            raise UpdateFailed(f"Robot not reachable: {err} (next attempt in {backoff} s)") from err
        if self._failures:
            async_close_reauth(self.hass, self.config_entry)
            _LOGGER.debug("Robot answers again after %s failed attempt(s), %.0f s without answer",
                          self._failures, time.monotonic() - (self._fail_since or time.monotonic()))
        self._failures = 0
        self._fail_since = None
        self._reset_token_suspicion()

        session_before = self.tracker.session
        finished, dirty = self.tracker.update(state.props, dt_util.now())
        self._update_map_session(state, session_before, finished)
        if self.charge_watch_enabled and self.charge_watch.update(state.props, time.monotonic()):
            _LOGGER.info("Charge watch in the dock: %s", self.charge_watch.reason or "ok again")
        dirty |= self.voice.sync(state.props)
        if finished:
            for listener in list(self._session_listeners):
                listener(finished)
        if dirty:
            self._save()
        self._auto_voice(state.props)

        rs = state.run_state
        now = time.monotonic()
        if rs == 5:
            if self._dock_prev_rs is not None and self._dock_prev_rs != 5:
                self._docked_at = now  # just docked (unknown after a restart in the dock)
        else:
            self._docked_at = None
        self._dock_prev_rs = rs
        if rs in ACTIVE_RUN_STATES or is_remote(state.props) or (
                self._unknown_since is not None and rs in KNOWN_RUN_STATES):  # bridged: look again soon
            interval = self.scan_active
        elif rs == 5 and self._watch_bin(now):
            interval = min(SCAN_BIN_WATCH, self.scan_docked)  # do not miss the removal of the bin
        else:
            interval = self.scan_docked
        due = self.voice.mute_due_in(state.props, time.monotonic())
        if due:  # mute in the dock right after the delay, not only at the next 30 s poll
            interval = min(interval, max(1.0, due + 0.5))
        self.update_interval = timedelta(seconds=interval)
        self._ensure_position_loop()
        return state

    def _watch_bin(self, now: float) -> bool:
        """Poll faster in the dock only when the bin (or the water tank) is likely to be removed."""
        p = self.persisted
        if p.bin_full or p.mop_remove:
            return True
        return (p.area_since_empty > 0 and self._docked_at is not None
                and now - self._docked_at < BIN_WATCH_AFTER_DOCK)

    def _reset_token_suspicion(self) -> None:
        self._token_suspect_since, self._token_suspect_count, self._token_refuted = None, 0, False
        self._token_replies = self.client.valid_replies

    def _check_token(self, err: Exception, now: float) -> None:
        """Ask for a new token when the robot stays reachable but answers no request for a long time.

        Silence is no proof: a robot with a wrong token is as silent as one that hangs. Polling therefore
        goes on, and the request is withdrawn as soon as the robot answers (async_close_reauth).
        """
        if self.client.valid_replies != self._token_replies:
            self._reset_token_suspicion()  # something was answered in the meantime: the token is right
        if not isinstance(err, (MiioNoReply, MiioTokenError)):
            self._reset_token_suspicion()  # offline: not a token problem
            return
        if self._token_suspect_since is None:
            self._token_suspect_since = now
        self._token_suspect_count += 1
        self._token_refuted |= isinstance(err, MiioTokenError)
        away = self.data is not None and self.data.run_state in ACTIVE_RUN_STATES
        limit = TOKEN_FAIL_AFTER_ACTIVE if away and not self._token_refuted else TOKEN_FAIL_AFTER
        if now - self._token_suspect_since >= limit and self._token_suspect_count >= TOKEN_FAIL_MIN_ATTEMPTS:
            self.config_entry.async_start_reauth(self.hass)  # does nothing while a request is already open

    def _count_outage(self) -> None:
        today = dt_util.now().date()
        if self._outage_day != today:
            self._outage_day, self.outages_today = today, 0
        self.outages_today += 1

    @callback
    def _auto_voice(self, props: dict) -> None:
        action = self.voice.wanted_action(props, self.tracker.cleaning_for_real, time.monotonic())
        if action and not self._voice_busy:
            self._voice_busy = True
            self.config_entry.async_create_background_task(
                self.hass, self._apply_voice(action), f"{DOMAIN}_voice")

    async def _apply_voice(self, action: str) -> None:
        on = action == "unmute"
        if not on:
            # set beforehand: a poll between command and answer would otherwise see
            # volume 0 and take it as "turned off by the user"
            self.persisted.muted_by_us = True
        try:
            await self._send("set_voice", [1 if on else 0, self.persisted.voice_volume])
            if on:
                self.persisted.muted_by_us = False
            self._save()
        except HomeAssistantError as err:
            if not on:
                self.persisted.muted_by_us = False
            _LOGGER.debug("Automatic voice %s failed: %s", action, err)
        finally:
            self._voice_busy = False
            if self.data is not None:
                self.async_update_listeners()  # show "voice output (current)" immediately, not only at the next poll

    # -- Map: sessions, position, saving ---------------------------------------------------
    @callback
    def _update_map_session(self, state: ViomiState, session_before, finished: dict | None) -> None:
        rs, prev = state.run_state, self._prev_rs
        session = self.tracker.session
        if session is not None and session_before is None:
            # new run -> new trail; after an HA restart in the middle of a cleaning keep the stored one
            if prev is not None or not len(self.map.trail):
                self.map.start_session()
            self._learn_undock = prev == 5
            at, rooms = self._start_rooms
            self._session_rooms = rooms if time.monotonic() - at < 120 else []
            self._map_changed()
        if session_before is not None and session is None:
            meta = finished or {"started": session_before.started.isoformat(), "ended": dt_util.now().isoformat(),
                                "area": session_before.cleaned_area()}
            self.map.finish_session(session_before.is_real(), meta)
            if session_before.is_real() and len(self._session_rooms) == 1:
                # cleaning of exactly one room: assign the regions under the trail to this room (learning)
                learned = self.map.learn_room(self._session_rooms[0])
                if learned:
                    _LOGGER.debug("Room learned from the trail: %s region(s)", len(learned))
            self._session_rooms = []
            self._map_changed(save_delay=2)
        if rs == 5 and prev == 4:  # just docked: the last point lies shortly before the dock
            self.map.learn_dock(self.map.trail.last)
            self._map_changed(save_delay=2)
        if rs != 2 and not self.measuring:
            self.position_valid = False
            self.cal_position = None
        if rs != prev and (rs == 5 or prev == 5):
            self._map_changed()  # display switches between the current and the last trail
        state.position = self.map.position
        self._prev_rs = rs

    @callback
    def async_add_map_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._map_listeners.append(listener)
        return lambda: self._map_listeners.remove(listener)

    @callback
    def _map_changed(self, save_delay: float = MAP_SAVE_DELAY) -> None:
        for listener in list(self._map_listeners):
            listener()
        self._schedule_map_save(save_delay)

    @callback
    def _schedule_map_save(self, delay: float) -> None:
        if self._map_save_cancel:
            if delay >= MAP_SAVE_DELAY:
                return  # saving is already scheduled
            self._map_save_cancel()

        @callback
        def _due(_now) -> None:
            self._map_save_cancel = None
            self.config_entry.async_create_background_task(self.hass, self._async_save_map(), f"{DOMAIN}_map_save")

        self._map_save_cancel = async_call_later(self.hass, delay, _due)

    async def _async_save_map(self) -> None:
        data = await self.hass.async_add_executor_job(self.map.to_dict)  # no compression in the event loop
        await self._map_store.async_save(data)

    @property
    def docked(self) -> bool:
        return self._state.run_state == 5

    @callback
    def _ensure_position_loop(self) -> None:
        if self._pos_task is not None and not self._pos_task.done():
            return
        props = self._state.props
        if props.get("run_state") in POSITION_RUN_STATES and not is_remote(props):
            self._pos_task = self.config_entry.async_create_background_task(
                self.hass, self._position_loop(), f"{DOMAIN}_position")

    def _read_positions(self) -> tuple[bool, bool, list[tuple[float, float]]]:
        """Executor: read get_curpos and apply it -> (map changed, points received, new points)."""
        raw = parse_positions(self.client.send("get_curpos", [], timeout=2.0, retries=0))
        if not raw:
            return False, False, []
        changed = self.map.add_positions(raw)
        return changed, True, list(self.map.last_new)

    async def _position_loop(self) -> None:
        """Record the trail with few gaps while cleaning, paused and returning."""
        paused_polls = 0
        while True:
            props = self._state.props
            rs = props.get("run_state")
            if rs not in POSITION_RUN_STATES or is_remote(props) or time.monotonic() < self._remote_until:
                return
            try:
                start = time.monotonic()
                changed, got, _new = await self.hass.async_add_executor_job(self._read_positions)
                if (took := time.monotonic() - start) > 0.3:
                    _LOGGER.debug("Position update took %.2f s", took)
            except MiioError as err:
                _LOGGER.debug("get_curpos: %s", err)
                changed, got = False, False
            if got and self._state.run_state == 2 and not self.measuring and not self.position_valid:
                # paused by hand: the robot stands still, the last reported position is valid
                pos = self.map.position[:2] if self.map.position else None
                if pos and pos != self._consumed_pos:
                    self.cal_position, self.position_valid = pos, True
            if changed:
                if self._learn_undock and len(self.map.trail):
                    self.map.learn_dock(self.map.trail.last)
                    self._learn_undock = False
                self._state.position = self.map.position
                self._map_changed()
            if rs == 2:
                paused_polls += 1
                interval = POSITION_INTERVAL if paused_polls < 4 and not self.position_valid else POSITION_INTERVAL_PAUSED
            else:
                paused_polls = 0
                interval = POSITION_INTERVAL
            await asyncio.sleep(interval)

    # -- Map: background and calibration -------------------------------------------------
    @property
    def _map_dir(self) -> Path:
        return Path(self.hass.config.path(".storage", DOMAIN, self.config_entry.entry_id))

    def _load_background_file(self, meta: dict):
        """Executor: load the original and recompute the crop (calibration is stored in original pixels)."""
        start = time.perf_counter()
        data = (self._map_dir / meta.get("file", BACKGROUND_FILE)).read_bytes()
        img = load_background(data)
        hide = meta.get("hide_grey", True)  # default since 0.3.3, also for images uploaded earlier
        view, box, _keep = prepare_view(img, hide)
        meta.update(crop=list(box), hide_grey=hide)
        regions = segment_rooms(view)
        _LOGGER.debug("Map image prepared in %.2f s", time.perf_counter() - start)
        return view, regions

    def _prepare_background(self, data: bytes, hide_grey: bool) -> tuple[object, dict]:
        """Executor: validate, find the map area, store the original as PNG."""
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("too_large")
        start = time.perf_counter()
        img = load_background(data)
        view, box, _keep = prepare_view(img, hide_grey)
        folder = self._map_dir
        folder.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        (folder / BACKGROUND_FILE).write_bytes(buf.getvalue())
        meta = {"file": BACKGROUND_FILE, "sha": hashlib.sha1(data).hexdigest()[:12],
                "size": list(img.size), "crop": list(box), "hide_grey": hide_grey}
        regions = segment_rooms(view)
        _LOGGER.debug("Map image prepared in %.2f s", time.perf_counter() - start)
        return view, meta, regions

    async def async_set_background(self, data: bytes | None, keep_calibration: bool = True,
                                   hide_grey: bool = True) -> None:
        """Apply a screenshot from the app (None = remove). Raises ValueError(reason)."""
        if data is None:
            await self.hass.async_add_executor_job(shutil.rmtree, self._map_dir, True)
            self.map.set_background(None, None, keep_calibration=False)
        else:
            img, meta, regions = await self.hass.async_add_executor_job(self._prepare_background, data, hide_grey)
            self.map.set_background(img, meta, keep_calibration, regions)
        self._map_changed(save_delay=1)

    async def async_set_hide_grey(self, hide_grey: bool) -> None:
        """Show/hide grey areas; the crop changes, the calibration stays."""
        meta = dict(self.map.background_meta or {})
        if not meta:
            return
        meta["hide_grey"] = hide_grey
        img, regions = await self.hass.async_add_executor_job(self._load_background_file, meta)
        self.map.set_background(img, meta, keep_calibration=True, regions=regions)
        self._map_changed(save_delay=1)

    async def async_remove_map_files(self) -> None:
        await self.hass.async_add_executor_job(shutil.rmtree, self._map_dir, True)

    async def async_measure_position(self) -> tuple[float, float]:
        """Determine the robot's position for calibration.

        Positions are only reported while really cleaning: start briefly, pause after the first point.
        The robot turns on the spot (self-check) and stays in place.
        Calling again always measures again (e.g. if the robot moved during the measurement).
        """
        if self.measuring:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measure_running")
        self.measuring = True
        self.position_valid = False
        self.async_update_listeners()
        try:
            return await self._measure()
        finally:
            self.measuring = False
            self.async_update_listeners()
            self._map_changed(save_delay=2)

    async def _measure(self) -> tuple[float, float]:
        self._cancel_auto_return()
        if self._remote_task and not self._remote_task.done():
            self._remote_beat = 0.0
            await self._remote_task
        rs, mode = await self.hass.async_add_executor_job(
            lambda: self.client.send("get_prop", ["run_state", "mode"], timeout=COMMAND_TIMEOUT, retries=1))
        if rs in (2, *CLEANING_RUN_STATES):
            # end remote control, pause or cleaning: a start from pause would only resume and
            # let the robot drive on; from idle it turns on the spot instead
            await self._send(*CMD_EXIT_REMOTE)
            await asyncio.sleep(2)
        self._remote_until = 0.0
        self._check_mop_ready()
        self.map.start_session()  # every measurement gets its own trail
        await self._send(*cmd_start({**self.props, "mode": 0}))
        t0 = time.monotonic()
        deadline = t0 + MEASURE_TIMEOUT
        started = cleaning = False
        cleaning_since = 0.0
        fresh: list[tuple[float, float]] = []  # points newly reported since the start
        spot: tuple[float, float] | None = None
        while time.monotonic() < deadline:
            await asyncio.sleep(0.5 if cleaning else 1)  # fast once cleaning has started, so the robot hardly drives away
            try:
                rs, err, mode = await self.hass.async_add_executor_job(
                    lambda: self.client.send("get_prop", ["run_state", "err_state", "mode"], timeout=2.0, retries=1))
                started = started or rs in CLEANING_RUN_STATES
                if not started and time.monotonic() - t0 > START_VERIFY_SECONDS + 4:
                    # silently rejected (happens) -> do not wait 75 s
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="start_not_accepted")
                if is_error(err):
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="start_failed_error",
                                             translation_placeholders={"error": error_key(err), "code": str(err)})
                if rs in CLEANING_RUN_STATES and err != 2110:
                    if not cleaning:
                        cleaning, cleaning_since = True, time.monotonic()
                    _changed, _got, new = await self.hass.async_add_executor_job(self._read_positions)
                    fresh.extend(new)
                    # after the start the robot often reports (0, 0) once before its real position.
                    # only the turn on the spot is valid: 3 new points close together.
                    spot = spin_spot(fresh)
                    if spot:
                        break
                    if (time.monotonic() - cleaning_since > 12 and len(fresh) >= 2
                            and math.dist(fresh[-1], fresh[-2]) < 0.5):
                        spot = fresh[-1]  # no turn detected: last connected point
                        break
            except MiioError as err:
                _LOGGER.debug("Measure position: %s", err)
        await self._send(*cmd_pause({"mode": 0}))
        if spot is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="position_timeout")
        # keep reading after the pause: if the robot drove on a bit before stopping, the last point counts
        for _ in range(3):
            await asyncio.sleep(1)
            try:
                _changed, again, new = await self.hass.async_add_executor_job(self._read_positions)
            except MiioError:
                continue
            for p in new:
                if math.dist(p, spot) <= 0.5:  # drive out of the turn, no jumps
                    spot = p
            if again:
                break
        self._state.props["run_state"] = 2
        self.cal_position = spot
        self.position_valid = True
        self._consumed_pos = None
        self._state.position = self.map.position
        self._refresh_soon()
        _LOGGER.debug("Position determined from %s new point(s)", len(fresh))
        return spot

    @property
    def current_room(self) -> tuple[int, str] | None:
        """(Room ID, name) at the robot's position, if the map is calibrated and the room is assigned."""
        pos = self.map.position
        if not pos or self.docked:
            return None
        rid = self.map.room_at(pos[0], pos[1])
        if rid is None:
            return None
        return rid, self._state.rooms.get(rid, str(rid))

    async def async_map_room(self, x: float, y: float, room: str | int | None) -> None:
        """Assign the room region at (x, y) in the map image to a room; empty room = remove the assignment."""
        if self.map.background is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_background")
        rid: int | None = None
        if room not in (None, ""):
            known = self._state.rooms
            key = str(room).strip()
            by_name = {name.casefold(): i for i, name in known.items()}
            if key.isdigit() and int(key) in known:
                rid = int(key)
            elif key.casefold() in by_name:
                rid = by_name[key.casefold()]
            else:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="unknown_room",
                    translation_placeholders={"room": key})
        try:
            self.map.assign_room(float(x), float(y), rid)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=str(err)) from err
        self._map_changed(save_delay=2)
        self.async_update_listeners()

    def _release_if_current(self, point) -> None:
        """The removed point was the robot's current position: the spot can be tapped again without a new measurement."""
        if point and self._state.run_state == 2 and self._consumed_pos == (point.x, point.y):
            self.cal_position, self.position_valid, self._consumed_pos = self._consumed_pos, True, None

    async def async_calibrate(self, action: str, x: float | None = None, y: float | None = None,
                              index: int | None = None) -> None:
        if action in ("add_point", "set_dock") and (x is None or y is None):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="xy_required")
        if self.map.background is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_background")
        if action == "add_point":
            if not self.position_valid or self.cal_position is None:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="position_unknown")
            pos = self.cal_position
            try:
                self.map.add_cal_point(pos[0], pos[1], float(x), float(y))
            except ValueError as err:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key=str(err)) from err
            # position is used up: move the robot elsewhere and measure again for the next point
            self._consumed_pos = pos
            self.position_valid = False
        elif action == "undo":
            last = self.map.cal_points[-1] if self.map.cal_points else None
            self.map.undo_cal_point()
            self._release_if_current(last)
        elif action == "remove_point":
            if index is None or not 1 <= index <= len(self.map.cal_points):
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="index_required")
            removed = self.map.remove_cal_point(index - 1)
            self._release_if_current(removed)
        elif action == "redo":
            p = self.map.redo_cal_point()
            if p and self._consumed_pos is None and self.cal_position == (p.x, p.y):
                self._consumed_pos = self.cal_position  # a restored point uses the position again
                self.position_valid = False
        elif action == "reset":
            self.map.reset_calibration()
        elif action == "set_dock":
            self.map.set_dock_px(float(x), float(y))
        elif action == "clear_dock":
            self.map.set_dock_px(None, None)
        self._map_changed(save_delay=2)
        self.async_update_listeners()

    # -- Commands -------------------------------------------------------------------
    @callback
    def _refresh_soon(self, delay: float = 1.5) -> None:
        """Wait briefly after a command (the robot applies the state with a delay), then poll again."""

        async def _later() -> None:
            await asyncio.sleep(delay)
            await self.async_refresh()

        self.config_entry.async_create_background_task(self.hass, _later(), f"{DOMAIN}_refresh")

    @property
    def props(self) -> dict:
        return self._state.props

    async def _send(self, method: str, params: list):
        try:
            return await self.hass.async_add_executor_job(
                lambda: self.client.send(method, params, timeout=COMMAND_TIMEOUT, retries=1))
        except MiioDeviceError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="command_rejected",
                                     translation_placeholders={"command": method, "error": str(err.error)}) from err
        except MiioError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_response",
                                     translation_placeholders={"command": method}) from err

    async def async_command(self, method: str, params: list, refresh: bool = True,
                            optimistic: tuple[str, object] | None = None) -> None:
        await self._send(method, params)
        if optimistic:
            # apply the value immediately (UI, checks before starting); the poll confirms it
            self._state.props[optimistic[0]] = optimistic[1]
            self.async_update_listeners()
        if refresh:
            self._refresh_soon()

    def _check_mop_ready(self) -> None:
        props = self.props
        if props.get("is_mop") in (1, 2):
            if props.get("box_type") not in WATER_BINS:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="water_tank_missing")
            if props.get("mop_type") != 1:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="mop_pad_missing")

    async def _prepare_start(self, room_ids: list[int] | None = None) -> None:
        """Checks and preparation before every start (whole home, rooms, zones, point)."""
        self._check_mop_ready()
        self._cancel_auto_return()
        if self.persisted.muted_by_us and self.persisted.voice_on:
            await self._send("set_voice", [1, self.persisted.voice_volume])
            self.persisted.muted_by_us = False
            self._save()
        self._start_rooms = (time.monotonic(), list(room_ids or []))

    async def async_start(self, room_ids: list[int] | None = None) -> None:
        await self._prepare_start(room_ids)
        method, params = (cmd_clean_rooms(self.props, room_ids) if room_ids
                          else cmd_start(self.props, self._point_target_tuple()))
        await self._send(method, params)
        await self._verify_started()
        self._refresh_soon()

    async def _verify_started(self) -> None:
        """The robot confirms every command with 'ok' but sometimes silently rejects the start."""
        for _ in range(START_VERIFY_SECONDS):
            await asyncio.sleep(1)
            try:
                rs, err = await self.hass.async_add_executor_job(
                    lambda: self.client.send("get_prop", ["run_state", "err_state"]))
            except MiioError:
                continue
            if rs in CLEANING_RUN_STATES:
                return
            if is_error(err):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="start_failed_error",
                                         translation_placeholders={"error": error_key(err), "code": str(err)})
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="start_not_accepted")

    async def async_pause(self) -> None:
        await self.async_command(*cmd_pause(self.props, self._point_target_tuple()))

    async def async_stop(self) -> None:
        await self.async_command(*cmd_stop(self.props))

    # -- Zone cleaning and "go to" ------------------------------------------------------
    def _point_target_tuple(self) -> tuple[float, float] | None:
        point = self.persisted.point_target
        return (float(point[0]), float(point[1])) if point else None

    def _to_m(self, x: float, y: float, coordinates: str) -> tuple[float, float]:
        if coordinates == COORD_MM:
            return float(x) / 1000, float(y) / 1000
        if coordinates != COORD_MAP:
            return float(x), float(y)
        try:
            return self.map.px_to_m(x, y)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=str(err)) from err

    def _zones_m(self, zones: list, coordinates: str, repeats: int = 1) -> list[tuple[tuple, int]]:
        """(Rectangle in metres, passes) per zone; a zone is [x1, y1, x2, y2] or [x1, y1, x2, y2, passes].

        A rectangle drawn on a rotated map becomes its bounding box in robot axes.
        """
        out: list[tuple[tuple, int]] = []
        for zone in zones or []:
            if not isinstance(zone, (list, tuple)) or len(zone) not in (4, 5):
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zone_invalid")
            passes = int(zone[4]) if len(zone) == 5 else int(repeats)
            if not 1 <= passes <= MAX_REPEATS:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zone_invalid")
            x1, y1, x2, y2 = (float(v) for v in zone[:4])
            corners = [self._to_m(px, py, coordinates) for px, py in ((x1, y1), (x1, y2), (x2, y1), (x2, y2))]
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            rect = (round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3))
            if rect[2] - rect[0] < MIN_ZONE_SIDE - 0.001 or rect[3] - rect[1] < MIN_ZONE_SIDE - 0.001:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zone_too_small")
            if self.map.touches_rooms(*rect) is False:  # unreachable: the robot would wander without an error
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zone_outside_rooms")
            out.append((rect, passes))
        if not out:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zone_invalid")
        if sum(passes for _rect, passes in out) > MAX_ZONES:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="too_many_zones",
                                         translation_placeholders={"max": str(MAX_ZONES)})
        return out

    async def _start_target(self, commands: list[tuple[str, list]]) -> None:
        await self._prepare_start()
        before = {prop: self.props.get(prop) for prop, _cmd in RESTORE_AFTER_UPLOADMAP}
        await self._send(*commands[0])  # set_uploadmap: the robot resets some settings here (seen: suction)
        await self._restore_settings(before)
        for method, params in commands[1:]:
            await self._send(method, params)
        await self._verify_started()
        self._refresh_soon()

    async def _restore_settings(self, before: dict[str, Any]) -> None:
        """Send back every setting that changed (or all, when they cannot be read)."""
        names = [prop for prop, _cmd in RESTORE_AFTER_UPLOADMAP]
        try:
            values = await self.hass.async_add_executor_job(
                lambda: self.client.send("get_prop", names, timeout=COMMAND_TIMEOUT, retries=1))
            now = dict(zip(names, values, strict=False))
        except MiioError:
            now = {}
        for prop, cmd in RESTORE_AFTER_UPLOADMAP:
            if before.get(prop) is not None and now.get(prop) != before[prop]:
                _LOGGER.debug("Restoring %s after switching the map mode", prop)
                await self._send(cmd, [before[prop]])

    async def async_clean_zones(self, zones: list, repeats: int = 1, coordinates: str = COORD_MAP) -> None:
        await self._start_target(cmd_zones(self._zones_m(zones, coordinates, repeats)))

    async def async_clean_spot_at(self, x: float, y: float, coordinates: str = COORD_MAP) -> None:
        point = self._to_m(x, y, coordinates)
        if self.map.touches_rooms(point[0] - SPOT_CHECK, point[1] - SPOT_CHECK,
                                  point[0] + SPOT_CHECK, point[1] + SPOT_CHECK) is False:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="spot_outside_rooms")
        target = (round(point[0], 3), round(point[1], 3))
        self.persisted.point_target = list(target)  # stored: pause/resume also work after a restart
        self._save()
        await self._start_target(cmd_clean_spot(*target))

    # -- Saved zones and points (buttons) ----------------------------------------------
    @callback
    def async_add_target_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._target_listeners.append(listener)
        return lambda: self._target_listeners.remove(listener)

    def _targets_changed(self) -> None:
        self._save()
        self.targets_version += 1
        for listener in list(self._target_listeners) + list(self._map_listeners):  # buttons, map attributes
            listener()
        self.async_update_listeners()

    def _find_target(self, name: str) -> dict | None:
        key = str(name).strip().casefold()
        return next((t for t in self.persisted.targets if t["name"].casefold() == key or t["id"] == key), None)

    async def async_save_target(self, name: str, zones: list | None = None, repeats: int = 1,
                                x: float | None = None, y: float | None = None,
                                coordinates: str = COORD_MAP) -> None:
        name = str(name or "").strip()
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="name_required")
        if zones:
            rects = self._zones_m(zones, coordinates, repeats)
            data: dict = {"kind": "zone", "zones": [[*rect, passes] for rect, passes in rects]}
        elif x is not None and y is not None:
            px, py = self._to_m(x, y, coordinates)
            data = {"kind": "point", "point": [round(px, 3), round(py, 3)]}
        else:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="target_required")
        existing = self._find_target(name)
        if existing:
            if existing["kind"] != data["kind"]:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="name_in_use",
                                             translation_placeholders={"name": name})
            target_id = existing["id"]  # same id: the button stays
            existing.clear()
            existing.update({"id": target_id, "name": name, **data})
        else:
            if len(self.persisted.targets) >= MAX_TARGETS:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="too_many_targets",
                                             translation_placeholders={"max": str(MAX_TARGETS)})
            ids = {t["id"] for t in self.persisted.targets}
            new_id = secrets.token_hex(4)
            while new_id in ids:
                new_id = secrets.token_hex(4)
            self.persisted.targets.append({"id": new_id, "name": name, **data})
        self._targets_changed()

    async def async_delete_target(self, name: str) -> None:
        target = self._find_target(name)
        if target is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_target",
                                         translation_placeholders={"name": str(name)})
        self.persisted.targets.remove(target)
        self._targets_changed()

    async def async_run_target(self, target_id: str) -> None:
        target = next((t for t in self.persisted.targets if t["id"] == target_id), None)
        if target is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_target",
                                         translation_placeholders={"name": target_id})
        if target["kind"] == "zone":
            # zones saved before 0.6.0b1 have four numbers and one "repeats" for all
            await self.async_clean_zones(target["zones"], int(target.get("repeats", 1)), coordinates=COORD_ROBOT)
        else:
            await self.async_clean_spot_at(target["point"][0], target["point"][1], coordinates=COORD_ROBOT)

    async def async_return_home(self) -> None:
        self._cancel_auto_return()
        await self.async_command(*CMD_HOME)

    async def async_locate(self) -> None:
        await self.async_command(*CMD_LOCATE, refresh=False)

    async def async_set_fan_speed(self, key: str) -> None:
        value = {v: k for k, v in FAN_SPEED.items()}[key]
        await self.async_command("set_suction", [value], optimistic=("suction_grade", value))

    async def async_set_water_grade(self, key: str) -> None:
        value = {v: k for k, v in WATER_GRADE.items()}[key]
        await self.async_command("set_suction", [value], optimistic=("water_grade", value))

    async def async_set_clean_mode(self, key: str) -> None:
        value = {v: k for k, v in CLEAN_MODE.items()}[key]
        if value in (1, 2) and self.props.get("box_type") not in WATER_BINS:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="water_tank_missing")
        await self.async_command("set_mop", [value], optimistic=("is_mop", value))

    async def async_set_repeat(self, on: bool) -> None:
        await self.async_command("set_repeat", [1 if on else 0], optimistic=("repeat_state", 1 if on else 0))

    async def async_set_dnd(self, on: bool) -> None:
        d = self._state.dnd
        if not (isinstance(d, list) and len(d) == 5):
            # never invent times: only switch the robot's own do-not-disturb period on or off
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="dnd_unknown")
        params = [1 if on else 0, d[1], d[2], d[3], d[4]]
        await self._send("set_notdisturb", params)
        self._state.dnd = params
        self.async_update_listeners()

    async def async_set_voice(self, on: bool) -> None:
        p = self.persisted
        if on:
            stay_muted = p.mute_in_dock and self._state.run_state == 5
            if not stay_muted:
                await self._send("set_voice", [1, p.voice_volume])
            p.voice_on, p.muted_by_us = True, stay_muted
        else:
            await self._send("set_voice", [0, p.voice_volume])
            p.voice_on, p.muted_by_us = False, False
        self._save()
        self._refresh_soon()

    async def async_set_volume(self, volume: int) -> None:
        p = self.persisted
        p.voice_volume = volume
        if p.voice_on and not p.muted_by_us:
            await self._send("set_voice", [1, volume])
        self._save()
        self._refresh_soon()

    async def async_set_mute_in_dock(self, on: bool) -> None:
        self.persisted.mute_in_dock = on
        self._save()
        self._auto_voice(self.props)
        self.async_update_listeners()

    async def async_fetch_rooms(self) -> None:
        """Read the room list again right away (for the area mapping)."""
        try:
            rooms, map_id = parse_rooms(await self.hass.async_add_executor_job(
                lambda: self.client.send("get_ordertime", [], timeout=COMMAND_TIMEOUT, retries=1)))
        except MiioError as err:
            _LOGGER.debug("get_ordertime failed: %s", err)
            return
        if rooms:
            self._state.rooms, self._state.map_id = rooms, map_id
            self._extra_due["get_ordertime"] = time.monotonic() + ROOMS_EVERY
            self.async_update_listeners()

    async def async_bin_emptied(self) -> None:
        if self.tracker.bin_emptied():
            self._save()
        self.async_update_listeners()

    # -- Remote control ---------------------------------------------------------------
    async def async_remote(self, direction: str) -> None:
        now = time.monotonic()
        if direction in DIRECTIONS:
            self._cancel_auto_return()
            self._remote_dir = DIRECTIONS[direction]
            self._remote_beat = now
            self._remote_until = now + 3
            if self._remote_task is None or self._remote_task.done():
                self._remote_task = self.config_entry.async_create_background_task(
                    self.hass, self._remote_loop(), f"{DOMAIN}_remote")
            return
        # stop / exit
        self._remote_beat = 0.0
        if self._remote_task and not self._remote_task.done():
            await self._remote_task
        else:
            await self._send("set_direction", [DIRECTION_STOP])
        if direction == "stop" and time.monotonic() - self._remote_beat < REMOTE_HEARTBEAT:
            # a new direction arrived while stopping (joystick moved out of the dead zone)
            self._remote_task = self.config_entry.async_create_background_task(
                self.hass, self._remote_loop(), f"{DOMAIN}_remote")
            return
        if direction == "exit":
            await self._send(*CMD_EXIT_REMOTE)
            self._schedule_auto_return()
        self._remote_until = 0.0
        self._refresh_soon()

    async def _remote_loop(self) -> None:
        try:
            while time.monotonic() - self._remote_beat < REMOTE_HEARTBEAT:
                t0 = time.monotonic()
                self._remote_until = t0 + 3
                try:
                    await self.hass.async_add_executor_job(
                        lambda: self.client.send("set_direction", [self._remote_dir], timeout=1.0, retries=0))
                except MiioError as err:
                    _LOGGER.debug("set_direction: %s", err)
                await asyncio.sleep(max(0.0, REMOTE_INTERVAL - (time.monotonic() - t0)))
        finally:
            try:
                await self.hass.async_add_executor_job(
                    lambda: self.client.send("set_direction", [DIRECTION_STOP], timeout=2.0, retries=1))
            except MiioError as err:
                _LOGGER.warning("Remote control stop not confirmed: %s", err)
            self._schedule_auto_return()

    # -- Automatic return after remote control --------------------------------
    @callback
    def _cancel_auto_return(self) -> None:
        if self._return_cancel:
            self._return_cancel()
            self._return_cancel = None
        if self.auto_return_at is not None:
            self.auto_return_at = None
            self.async_update_listeners()

    @callback
    def _schedule_auto_return(self) -> None:
        """Delay from the last joystick movement; every new movement restarts it."""
        if not self.remote_auto_return:
            return
        if self._return_cancel:
            self._return_cancel()
        self._return_cancel = async_call_later(self.hass, self.remote_return_delay, self._auto_return_due)
        self.auto_return_at = dt_util.now() + timedelta(seconds=self.remote_return_delay)
        self.async_update_listeners()

    @callback
    def _auto_return_due(self, _now) -> None:
        self._return_cancel = None
        self.auto_return_at = None
        self.config_entry.async_create_background_task(self.hass, self._auto_return(), f"{DOMAIN}_auto_return")

    async def _auto_return(self) -> None:
        try:
            rs, mode = await self.hass.async_add_executor_job(
                lambda: self.client.send("get_prop", ["run_state", "mode"]))
        except MiioError as err:
            _LOGGER.warning("Automatic return: could not read the state: %s", err)
            return
        remote = is_remote({"run_state": rs, "mode": mode})
        # only send it back if it is standing around after remote control (not cleaning, not docked)
        if remote or rs in (0, 1):
            _LOGGER.info("Remote control unused for %s s, robot returns to the dock", self.remote_return_delay)
            try:
                await self._send(*CMD_HOME)
            except HomeAssistantError as err:
                _LOGGER.warning("Automatic return failed: %s", err)
            self._refresh_soon()
        else:
            self.async_update_listeners()
