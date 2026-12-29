"""The whole integration with a simulated robot: entities, actions, sessions, map, remote control."""

from __future__ import annotations

import asyncio
import io
from datetime import timedelta
from unittest.mock import patch

import pytest

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.entity_platform import async_get_platforms
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.viomi_local import diagnostics
from custom_components.viomi_local.const import DOMAIN, MAX_UPLOAD_BYTES
from custom_components.viomi_local.miio import MiioDeviceError, MiioNoReply, MiioTimeout

from .conftest import DEVICE_ID
from .fake_robot import FakeRobot
from .test_mapping import px, screenshot

VACUUM = "vacuum.viomi_v8"


def eid(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{DEVICE_ID}_{key}")
    assert entity_id, key
    return entity_id


def obj(hass: HomeAssistant, platform: str, entity_id: str):
    for p in async_get_platforms(hass, DOMAIN):
        if p.domain == platform and entity_id in p.entities:
            return p.entities[entity_id]
    raise AssertionError(entity_id)


async def refresh(hass: HomeAssistant, c) -> None:
    await c.async_refresh()
    await hass.async_block_till_done()


async def settle(hass: HomeAssistant, robot: FakeRobot, c) -> None:
    """Dock the robot so that background loops end, then let everything finish."""
    robot.dock()
    await refresh(hass, c)
    robot.clock.t += 5
    await hass.async_block_till_done()


async def until(cond, what: str = "condition") -> None:
    """Wait for a command that a background task sends in the executor (real time, at most 3 s)."""
    for _ in range(300):
        if cond():
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"timed out waiting for {what}")


async def call(hass: HomeAssistant, domain: str, service: str, entity_id: str, **data) -> None:
    await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True)


# -- Setup, entities, diagnostics ------------------------------------------------------------------
async def test_entities_after_setup(hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot) -> None:
    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(VACUUM)
    assert state.state == "docked"
    assert state.attributes["status"] == "docked_full" and state.attributes["rooms"]["11"] == "Living room"
    assert hass.states.get(eid(hass, "sensor", "battery")).state == "100"
    assert hass.states.get(eid(hass, "sensor", "status")).state == "docked_full"
    assert hass.states.get(eid(hass, "sensor", "bin_type")).state == "vacuum"
    assert hass.states.get(eid(hass, "sensor", "main_brush_wear")).state == "25"
    assert hass.states.get(eid(hass, "select", "fan_speed")).state == "standard"
    assert hass.states.get(eid(hass, "switch", "do_not_disturb")).state == "on"
    assert float(hass.states.get(eid(hass, "number", "voice_volume")).state) == 7
    assert hass.states.get(eid(hass, "binary_sensor", "bin_full")).state == "off"
    assert hass.states.get(eid(hass, "binary_sensor", "dock_not_charging")).state == "off"
    room_button = er.async_get(hass).async_get(eid(hass, "button", "clean_room_12"))
    assert room_button.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    data = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    assert data["device"]["model"] == "viomi.vacuum.v8" and data["rooms"] == {"count": 3}
    assert "host" not in str(data["entry"]) or data["entry"]["configured"] == ["host", "token"]
    await settle(hass, robot, coordinator)


async def test_charge_watch_option_off_removes_entity(hass: HomeAssistant, entry: MockConfigEntry, coordinator,
                                                      robot) -> None:
    entity_id = eid(hass, "binary_sensor", "dock_not_charging")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "dock_charge_watch": False})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get(entity_id) is None
    await settle(hass, robot, entry.runtime_data)


# -- Vacuum actions ----------------------------------------------------------------------------------
async def test_vacuum_commands(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, "vacuum", "start", VACUUM)
    assert ("set_mode_withroom", [0, 1, 0]) in robot.calls
    await refresh(hass, coordinator)
    assert hass.states.get(VACUUM).state == "cleaning"
    await call(hass, "vacuum", "pause", VACUUM)
    await call(hass, "vacuum", "stop", VACUUM)
    await call(hass, "vacuum", "return_to_base", VACUUM)
    await call(hass, "vacuum", "locate", VACUUM)
    await call(hass, "vacuum", "set_fan_speed", VACUUM, fan_speed="turbo")
    await call(hass, "vacuum", "send_command", VACUUM, command="set_resetpos", params=[1])
    await call(hass, "vacuum", "send_command", VACUUM, command="custom")
    assert {"set_charge", "set_resetpos", "set_suction", "custom"} <= set(robot.methods())
    assert robot.props["suction_grade"] == 3
    await settle(hass, robot, coordinator)


async def test_clean_rooms(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, DOMAIN, "clean_rooms", VACUUM, rooms=["kitchen", "11", "Kitchen"])
    assert robot.started_rooms == [12, 11]
    with pytest.raises(ServiceValidationError):
        await call(hass, DOMAIN, "clean_rooms", VACUUM, rooms=["Garage"])
    vac = obj(hass, "vacuum", VACUUM)
    segments = await vac.async_get_segments()
    assert [s.name for s in segments] == ["Living room", "Kitchen", "Bedroom"]
    await vac.async_clean_segments(["13"])
    assert robot.started_rooms == [13]
    await settle(hass, robot, coordinator)


async def test_room_change_creates_issue(hass: HomeAssistant, coordinator, robot) -> None:
    vac = obj(hass, "vacuum", VACUUM)
    await vac.async_get_segments()
    with patch.object(type(vac), "last_seen_segments", new=property(lambda self: [
            type(s)(id=s.id, name=s.name + "x") for s in self._segments()])), \
            patch.object(type(vac), "async_create_segments_issue") as issue:
        await refresh(hass, coordinator)
        await refresh(hass, coordinator)
    issue.assert_called_once()
    await settle(hass, robot, coordinator)


async def test_start_rejected_and_errors(hass: HomeAssistant, coordinator, robot) -> None:
    robot.accept_start = False
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, "vacuum", "start", VACUUM)
    assert err.value.translation_key == "start_not_accepted"
    robot.accept_start, robot.start_err = True, 0
    robot.errors["get_prop"] = MiioTimeout("x")  # verification cannot read: still not confirmed

    robot.errors.pop("get_prop")
    robot.props["err_state"] = 501
    robot.accept_start = False
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, "vacuum", "start", VACUUM)
    assert err.value.translation_key == "start_failed_error"
    robot.props["err_state"] = 2105
    robot.errors["set_charge"] = MiioDeviceError("set_charge", {"code": -1})
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, "vacuum", "return_to_base", VACUUM)
    assert err.value.translation_key == "command_rejected"
    robot.errors["set_charge"] = MiioTimeout("x")
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, "vacuum", "return_to_base", VACUUM)
    assert err.value.translation_key == "no_response"
    robot.errors.clear()
    # mopping without water tank / mop pad
    robot.props.update(is_mop=1, box_type=1)
    await refresh(hass, coordinator)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "vacuum", "start", VACUUM)
    assert err.value.translation_key == "water_tank_missing"
    robot.props.update(box_type=3, mop_type=0)
    await refresh(hass, coordinator)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "vacuum", "start", VACUUM)
    assert err.value.translation_key == "mop_pad_missing"
    await settle(hass, robot, coordinator)


async def test_start_while_verification_cannot_read(hass: HomeAssistant, coordinator, robot) -> None:
    real = robot.handle
    reads = {"n": 0}

    def flaky(method, params):
        if method == "get_prop" and len(params) == 2 and reads["n"] < 2:
            reads["n"] += 1
            raise MiioTimeout("x")
        return real(method, params)

    robot.handle = flaky
    await call(hass, "vacuum", "start", VACUUM)
    assert reads["n"] == 2
    robot.handle = real
    await settle(hass, robot, coordinator)


# -- Selects, switches, number, buttons -----------------------------------------------------------------
async def test_settings_entities(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, "select", "select_option", eid(hass, "select", "fan_speed"), option="silent")
    await call(hass, "select", "select_option", eid(hass, "select", "water_grade"), option="high")
    assert robot.props["suction_grade"] == 0 and robot.props["water_grade"] == 13
    with pytest.raises(ServiceValidationError):
        await call(hass, "select", "select_option", eid(hass, "select", "clean_mode"), option="mop")
    robot.props["box_type"] = 3
    await refresh(hass, coordinator)
    await call(hass, "select", "select_option", eid(hass, "select", "clean_mode"), option="vacuum_and_mop")
    assert robot.props["is_mop"] == 1
    await call(hass, "switch", "turn_on", eid(hass, "switch", "repeat_cleaning"))
    await call(hass, "switch", "turn_off", eid(hass, "switch", "repeat_cleaning"))
    await call(hass, "switch", "turn_off", eid(hass, "switch", "do_not_disturb"))
    assert robot.dnd == [0, 23, 0, 6, 30]
    await call(hass, "switch", "turn_on", eid(hass, "switch", "do_not_disturb"))
    await call(hass, "number", "set_value", eid(hass, "number", "voice_volume"), value=5)
    assert robot.props["v_state"] == 5
    await call(hass, "switch", "turn_off", eid(hass, "switch", "voice"))
    assert robot.props["v_state"] == 0
    await call(hass, "number", "set_value", eid(hass, "number", "voice_volume"), value=6)  # stays off
    await call(hass, "switch", "turn_on", eid(hass, "switch", "voice"))
    assert robot.props["v_state"] == 6
    await call(hass, "button", "press", eid(hass, "button", "locate"))
    coordinator.persisted.area_since_empty = 12.0
    await call(hass, "button", "press", eid(hass, "button", "bin_emptied"))
    assert coordinator.persisted.area_since_empty == 0.0
    await call(hass, "button", "press", eid(hass, "button", "bin_emptied"))  # nothing to reset
    await settle(hass, robot, coordinator)


async def test_dnd_unknown(hass: HomeAssistant, entry: MockConfigEntry, robot) -> None:
    robot.dnd = None
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "switch", "turn_on", eid(hass, "switch", "do_not_disturb"))
    assert err.value.translation_key == "dnd_unknown"
    await settle(hass, robot, entry.runtime_data)


async def test_room_button(hass: HomeAssistant, coordinator, robot) -> None:
    registry = er.async_get(hass)
    entity_id = eid(hass, "button", "clean_room_12")
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(coordinator.config_entry.entry_id)
    await hass.async_block_till_done()
    c = coordinator.config_entry.runtime_data
    await call(hass, "button", "press", entity_id)
    assert robot.started_rooms == [12]
    await settle(hass, robot, c)


# -- Voice: mute in the dock --------------------------------------------------------------------------
async def test_mute_in_dock(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, "switch", "turn_on", eid(hass, "switch", "mute_in_dock"))
    robot.clock.t += 60  # after the delay
    await refresh(hass, coordinator)
    await until(lambda: robot.props["v_state"] == 0 and not coordinator._voice_busy, "muting")
    assert coordinator.persisted.muted_by_us
    assert hass.states.get(eid(hass, "sensor", "voice_status")).state == "muted_in_dock"
    await call(hass, "switch", "turn_on", eid(hass, "switch", "voice"))  # stays muted in the dock
    assert robot.props["v_state"] == 0
    await call(hass, "vacuum", "start", VACUUM)  # starting unmutes
    assert robot.props["v_state"] == 7
    robot.errors["set_voice"] = MiioTimeout("x")
    await settle(hass, robot, coordinator)
    robot.clock.t += 60
    n = len(robot.calls)
    await refresh(hass, coordinator)
    await until(lambda: ("set_voice", [0, 7]) in robot.calls[n:] and not coordinator._voice_busy, "muting")
    assert not coordinator.persisted.muted_by_us  # failed automatic muting is undone
    robot.errors.clear()
    await call(hass, "switch", "turn_off", eid(hass, "switch", "mute_in_dock"))


# -- Polling, dropouts, token ---------------------------------------------------------------------------
async def test_dropouts_and_failure(hass: HomeAssistant, coordinator, robot) -> None:
    robot.offline = True
    await refresh(hass, coordinator)
    assert coordinator.last_update_success and coordinator.outages_today == 1  # tolerated in the dock
    robot.clock.t += 400
    await refresh(hass, coordinator)
    assert not coordinator.last_update_success
    assert hass.states.get(VACUUM).state == "unavailable"
    for _ in range(21):
        await refresh(hass, coordinator)
    robot.offline = False
    await refresh(hass, coordinator)
    assert coordinator.last_update_success and hass.states.get(VACUUM).state == "docked"
    coordinator._outage_day = None
    coordinator._count_outage()
    assert coordinator.outages_today == 1
    await settle(hass, robot, coordinator)


def token_requests(hass: HomeAssistant) -> list:
    return [f for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
            if f["context"]["source"] == SOURCE_REAUTH]


async def test_silent_robot_token_request_and_recovery(
    hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot
) -> None:
    """Silence for more than 10 minutes in the dock: ask for the token, keep polling, withdraw it on recovery."""
    robot.errors["get_prop"] = MiioNoReply("No answer to get_prop")
    for _ in range(6):
        robot.clock.t += 150
        await refresh(hass, coordinator)
    assert len(token_requests(hass)) == 1
    assert ir.async_get(hass).issues.get(("homeassistant", f"config_entry_reauth_{DOMAIN}_{entry.entry_id}"))
    assert not coordinator.last_update_success
    assert coordinator._unsub_refresh is not None  # Home Assistant goes on polling

    robot.errors.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=400))  # the next regular poll
    await until(lambda: coordinator.last_update_success, "recovery")
    await hass.async_block_till_done()
    assert hass.states.get(VACUUM).state == "docked"
    assert token_requests(hass) == []
    assert not ir.async_get(hass).issues.get(("homeassistant", f"config_entry_reauth_{DOMAIN}_{entry.entry_id}"))
    await settle(hass, robot, coordinator)


@pytest.fixture
def no_position_loop(coordinator):
    """The position loop moves the simulated clock on its own; exact times need it switched off."""
    with patch.object(coordinator, "_ensure_position_loop"):
        yield


async def test_silent_robot_while_cleaning(hass: HomeAssistant, coordinator, robot, no_position_loop) -> None:
    """Hangs while cleaning (issue #4): no token request for up to 3 hours."""
    robot.props.update(run_state=3, err_state=0)
    await refresh(hass, coordinator)
    robot.errors["get_prop"] = MiioNoReply("No answer to get_prop")
    for _ in range(20):
        robot.clock.t += 300
        await refresh(hass, coordinator)
    assert not coordinator.last_update_success and token_requests(hass) == []
    for _ in range(18):
        robot.clock.t += 300
        await refresh(hass, coordinator)
    assert len(token_requests(hass)) == 1
    robot.errors.clear()
    await settle(hass, robot, coordinator)
    assert token_requests(hass) == []


async def test_recovery_keeps_reconfigure_open(hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot) -> None:
    result = await entry.start_reconfigure_flow(hass)
    robot.errors["get_prop"] = MiioNoReply("No answer to get_prop")
    await refresh(hass, coordinator)
    robot.errors.clear()
    await refresh(hass, coordinator)
    assert coordinator.last_update_success
    assert [f["flow_id"] for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)] == [result["flow_id"]]
    hass.config_entries.flow.async_abort(result["flow_id"])


@pytest.mark.parametrize("error", [MiioNoReply("x"), MiioTimeout("x"), ValueError("no JSON")])
async def test_silent_additional_request_keeps_status(hass: HomeAssistant, coordinator, robot, error) -> None:
    """Only the consumables stay unanswered: status valid, old values kept, no token request, others continue."""
    before = coordinator.data.consumables_raw
    robot.errors["get_consumables"] = error
    coordinator._extra_due.clear()
    n = len(robot.calls)
    for _ in range(8):
        robot.clock.t += 121
        await refresh(hass, coordinator)
        assert coordinator.last_update_success and coordinator._failures == 0
    methods = [m for m, _p in robot.calls[n:]]
    assert methods.count("get_consumables") == 8
    assert "get_notdisturb" in methods and "get_ordertime" in methods
    assert coordinator.data.consumables_raw == before and coordinator.outages_today == 0
    assert token_requests(hass) == []
    n = len(robot.calls)
    robot.clock.t += 5
    await refresh(hass, coordinator)
    assert "get_consumables" not in [m for m, _p in robot.calls[n:]]  # not with every poll
    robot.errors.clear()
    await settle(hass, robot, coordinator)


@pytest.mark.parametrize(("run_state", "state"), [(3, "cleaning"), (5, "docked")])
async def test_unknown_run_state_is_bridged(
    hass: HomeAssistant, coordinator, robot, no_position_loop, run_state, state
) -> None:
    """An unknown run_state for a moment: last values stay, next look after 5 s, not 30 s."""
    robot.props.update(run_state=run_state, err_state=0)
    await refresh(hass, coordinator)
    area, session = coordinator.persisted.area_since_empty, coordinator.tracker.session
    good = dict(robot.props)
    robot.props.update(run_state=-1, box_type=0)
    for _ in range(2):
        robot.clock.t += 30
        await refresh(hass, coordinator)
        assert hass.states.get(VACUUM).state == state
        assert coordinator.update_interval == timedelta(seconds=5)
    assert coordinator.persisted.area_since_empty == area and coordinator.tracker.session is session
    robot.clock.t += 31  # too long: show it
    await refresh(hass, coordinator)
    assert hass.states.get(VACUUM).state == "unknown"
    robot.props.update(good)
    await refresh(hass, coordinator)
    assert hass.states.get(VACUUM).state == state and coordinator._unknown_since is None
    await settle(hass, robot, coordinator)


async def test_midnight_and_unload(hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot) -> None:
    async_fire_time_changed(hass, dt_util.now().replace(hour=0, minute=0, second=6) + timedelta(days=1))
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


# -- Cleaning session with trail, event, image ---------------------------------------------------------
async def test_cleaning_session(hass: HomeAssistant, coordinator, robot) -> None:
    coordinator.tracker.min_minutes = 0  # the session runs on the test clock, wall time hardly passes
    await call(hass, "vacuum", "start", VACUUM)
    robot.props.update(err_state=0, s_area=0.0)
    await refresh(hass, coordinator)
    robot.curpos = [(0.1 * i, 0.0, 0.0, 1) for i in range(1, 30)]
    for _ in range(3):
        robot.clock.t += 60
        robot.props["s_area"] += 4.0
        robot.props["s_time"] += 1
        await refresh(hass, coordinator)
    await hass.async_block_till_done()
    assert len(coordinator.map.trail) > 0
    assert hass.states.get(eid(hass, "sensor", "area_since_emptied")).state == "12.0"
    image = obj(hass, "image", eid(hass, "image", "map"))
    assert (await image.async_image())[:4] == b"\x89PNG"
    await refresh(hass, coordinator)
    vac_state = hass.states.get(VACUUM)
    assert "position" in vac_state.attributes
    diag = await diagnostics.async_get_config_entry_diagnostics(hass, coordinator.config_entry)
    assert diag["session"]["real"] and diag["position_available"]
    robot.props["run_state"] = 4  # returning
    robot.clock.t += 600
    await refresh(hass, coordinator)
    robot.dock(area=12.0)
    await refresh(hass, coordinator)
    await hass.async_block_till_done()
    event_state = hass.states.get(eid(hass, "event", "cleaning_finished"))
    assert event_state.attributes["area"] == 12.0
    diag = await diagnostics.async_get_config_entry_diagnostics(hass, coordinator.config_entry)
    assert diag["persisted"]["last_cleaning"]["area"] == 12.0 and "started" not in diag["persisted"]["last_cleaning"]
    assert hass.states.get(eid(hass, "sensor", "cleanings_today")).state == "1"
    assert coordinator.map.dock_hint is not None
    assert coordinator.update_interval.total_seconds() == 5  # just docked with area to empty
    robot.clock.t += 2000
    await refresh(hass, coordinator)
    assert coordinator.update_interval.total_seconds() == 30
    await settle(hass, robot, coordinator)


# -- Map image, calibration, rooms ------------------------------------------------------------------------
def png_bytes() -> bytes:
    buf = io.BytesIO()
    screenshot().save(buf, "PNG")
    return buf.getvalue()


def out_px(c, x: float, y: float) -> tuple[float, float]:
    ox, oy = c.map.crop_offset
    sx, sy = px(x, y)
    return sx - ox, sy - oy


async def test_map_background_and_calibration(hass: HomeAssistant, coordinator, robot) -> None:
    c = coordinator
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="reset")
    assert err.value.translation_key == "no_background"
    assert c.map.touches_rooms(0, 0, 1, 1) is None  # no map image: unknown, zones are not blocked
    with pytest.raises(ServiceValidationError):
        await call(hass, DOMAIN, "map_room", VACUUM, x=1, y=1, room="Kitchen")
    with pytest.raises(ValueError, match="too_large"):
        await c.async_set_background(b"x" * (MAX_UPLOAD_BYTES + 1))
    await c.async_set_background(png_bytes())
    assert c.map.background is not None and c.map.regions
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="add_point")
    assert err.value.translation_key == "xy_required"
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="add_point", x=10, y=10)
    assert err.value.translation_key == "position_unknown"

    # calibrate with four "measured" positions
    for x, y in [(0.0, 3.5), (4.0, -4.2), (7.5, 3.8), (7.5, -4.5)]:
        c.cal_position, c.position_valid = (x, y), True
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="add_point", x=out_px(c, x, y)[0],
                   y=out_px(c, x, y)[1])
    assert c.map.fit is not None and not c.position_valid
    c.cal_position, c.position_valid = (0.2, 3.5), True
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="add_point", x=5, y=5)
    assert err.value.translation_key == "too_close"
    robot.props["run_state"] = 2
    await refresh(hass, coordinator)
    c._consumed_pos = (7.5, -4.5)
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="undo")
    assert c.position_valid and c.cal_position == (7.5, -4.5)  # the spot can be tapped again
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="redo")
    assert not c.position_valid
    with pytest.raises(ServiceValidationError):
        await call(hass, DOMAIN, "calibrate_map", VACUUM, action="remove_point", index=9)
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="remove_point", index=4)
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="redo")
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="set_dock", x=out_px(c, -0.5, 0)[0],
               y=out_px(c, -0.5, 0)[1])
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="clear_dock")
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="set_dock", x=10, y=10)

    # rooms
    await call(hass, DOMAIN, "map_room", VACUUM, x=out_px(c, 2.0, 2.3)[0], y=out_px(c, 2.0, 2.3)[1],
               room="Living room")
    await call(hass, DOMAIN, "map_room", VACUUM, x=out_px(c, 6.9, 3.8)[0], y=out_px(c, 6.9, 3.8)[1], room="12")
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "map_room", VACUUM, x=out_px(c, 1.7, -2.6)[0], y=out_px(c, 1.7, -2.6)[1],
                   room="Garage")
    assert err.value.translation_key == "unknown_room"
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "map_room", VACUUM, x=1, y=1, room="Bedroom")
    assert err.value.translation_key == "no_region_here"
    await call(hass, DOMAIN, "map_room", VACUUM, x=out_px(c, 6.9, 3.8)[0], y=out_px(c, 6.9, 3.8)[1], room="")
    robot.props.update(run_state=3, err_state=0)
    robot.curpos = [(2.0, 1.0, 0.0, 1), (2.05, 1.0, 0.0, 1)]
    await refresh(hass, coordinator)
    await hass.async_block_till_done()
    c.map.position = (2.0, 1.0, 0.0)
    assert c.current_room == (11, "Living room")
    assert c.map.touches_rooms(1.8, 2.1, 2.2, 2.5) is True
    assert c.map.touches_rooms(30.0, 30.0, 31.0, 31.0) is False
    with patch.object(type(c), "_ensure_position_loop", lambda self: None):
        await refresh(hass, coordinator)
    diag = await diagnostics.async_get_config_entry_diagnostics(hass, c.config_entry)
    assert diag["map"]["background"] and diag["map"]["rooms_assigned"] >= 1
    assert hass.states.get(eid(hass, "sensor", "current_room")).state == "Living room"
    image_state = hass.states.get(eid(hass, "image", "map"))
    assert image_state.attributes["regions"]
    await call(hass, DOMAIN, "calibrate_map", VACUUM, action="reset")
    assert c.map.fit is None and c.current_room is None
    await c.async_set_hide_grey(False)
    assert c.map.background_meta["hide_grey"] is False
    await c.async_set_background(None)
    assert c.map.background is None
    await c.async_set_hide_grey(True)  # nothing to do without image
    await c.async_remove_map_files()
    await settle(hass, robot, coordinator)


async def test_background_loaded_after_restart(hass: HomeAssistant, entry: MockConfigEntry, coordinator,
                                               robot) -> None:
    await coordinator.async_set_background(png_bytes())
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.map.background is not None and c.map.regions
    # broken file: warning, image dropped
    (c._map_dir / "background.png").write_bytes(b"broken")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.map.background is None
    await settle(hass, robot, entry.runtime_data)


# -- Measuring the position --------------------------------------------------------------------------------
async def test_measure_position(hass: HomeAssistant, coordinator, robot) -> None:
    c = coordinator
    real = robot.handle
    state = {"n": 0}

    def measuring(method, params):
        result = real(method, params)
        if method == "get_curpos" and robot.props["run_state"] == 3:
            state["n"] += 1
            # turn on the spot: points close together
            robot.curpos = [(1.0 + 0.01 * k, 2.0, 0.5 * k, 1) for k in range(state["n"] + 2)]
        return result

    robot.handle = measuring
    await call(hass, DOMAIN, "measure_position", VACUUM)
    assert c.position_valid and c.cal_position is not None
    assert ("set_mode_withroom", [0, 2, 0]) in robot.calls  # paused after measuring
    robot.handle = real
    # measuring while already measuring
    c.measuring = True
    with pytest.raises(ServiceValidationError):
        await c.async_measure_position()
    c.measuring = False
    await settle(hass, robot, coordinator)


async def test_measure_position_failures(hass: HomeAssistant, coordinator, robot) -> None:
    # without the background position polling, which would read the points as well
    patcher = patch.object(type(coordinator), "_ensure_position_loop", lambda self: None)
    patcher.start()
    robot.accept_start = False
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_measure_position()
    assert err.value.translation_key == "start_not_accepted"
    robot.accept_start, robot.start_err = True, 501
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_measure_position()
    assert err.value.translation_key == "start_failed_error"
    robot.start_err = 0
    robot.curpos = []  # cleaning, but no positions at all
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_measure_position()
    assert err.value.translation_key == "position_timeout"
    # robot drives straight: last connected point after 12 s
    robot.curpos = [(1.0, 1.0, 0, 1)]
    real = robot.handle
    n = {"i": 0, "failed": False}

    def straight(method, params):
        if method == "get_curpos":
            n["i"] += 1
            robot.curpos = [(1.0 + 0.2 * k, 1.0, 0, 1) for k in range(n["i"])]
        if method == "get_prop" and n["i"] == 3 and len(params) == 3 and not n["failed"]:
            n["failed"] = True  # one lost answer while measuring
            raise MiioTimeout("x")
        return real(method, params)

    robot.handle = straight
    robot.props["run_state"] = 3  # measuring from cleaning: exit first
    spot = await coordinator.async_measure_position()
    assert spot is not None
    robot.handle = real
    patcher.stop()
    await settle(hass, robot, coordinator)


# -- Remote control and automatic return ------------------------------------------------------------------
async def test_remote_control(hass: HomeAssistant, entry: MockConfigEntry, robot) -> None:
    hass.config_entries.async_update_entry(entry, options={"remote_auto_return": True, "remote_return_delay": 30})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="forward")
    await until(lambda: ("set_direction", [1]) in robot.calls, "set_direction")
    await refresh(hass, c)  # polling pauses during remote control
    robot.clock.t += 10  # no more heartbeats: the loop stops
    await hass.async_block_till_done()
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="stop")
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="exit")
    assert ("set_mode", [0]) in robot.calls and c.auto_return_at is not None
    robot.props.update(run_state=1, mode=0)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    await until(lambda: ("set_charge", [1]) in robot.calls, "automatic return")
    # automatic return, robot already cleaning again: nothing sent
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="exit")
    robot.props.update(run_state=3, mode=0)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=62))
    await hass.async_block_till_done()
    # automatic return cannot read the state / cannot send
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="exit")
    robot.errors["get_prop"] = MiioTimeout("x")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=93))
    await hass.async_block_till_done()
    robot.errors.clear()
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="exit")
    robot.props.update(run_state=1)
    robot.errors["set_charge"] = MiioTimeout("x")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=124))
    await hass.async_block_till_done()
    robot.errors.clear()
    # starting cancels the automatic return
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="exit")
    await call(hass, "vacuum", "return_to_base", VACUUM)
    assert c.auto_return_at is None
    # stop with a new direction arriving meanwhile, and a failing stop command
    robot.errors["set_direction"] = MiioTimeout("x")
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="left")
    robot.clock.t += 10
    await hass.async_block_till_done()
    robot.errors.clear()
    c._remote_beat = robot.clock.t + 100
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="stop")
    robot.clock.t += 200
    await hass.async_block_till_done()
    await settle(hass, robot, c)


async def test_measure_ends_remote_control(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, DOMAIN, "remote_control", VACUUM, direction="right")
    real = robot.handle
    k = {"n": 0}

    def spin(method, params):
        result = real(method, params)
        if method == "get_curpos" and robot.props["run_state"] == 3:
            k["n"] += 1
            robot.curpos = [(0.5 + 0.01 * j, 0.5, 0, 1) for j in range(k["n"] + 2)]
        return result

    robot.handle = spin
    await coordinator.async_measure_position()
    robot.handle = real
    await settle(hass, robot, coordinator)


async def test_fetch_rooms_failure(hass: HomeAssistant, coordinator, robot) -> None:
    robot.errors["get_ordertime"] = MiioTimeout("x")
    await coordinator.async_fetch_rooms()
    robot.errors.clear()
    robot.schedules = []
    await coordinator.async_fetch_rooms()
    assert coordinator.data.rooms
    robot.errors["get_consumables"] = MiioDeviceError("get_consumables", {"code": -1})
    robot.errors["get_ordertime"] = MiioDeviceError("get_ordertime", {"code": -1})
    coordinator._extra_due.clear()
    await refresh(hass, coordinator)
    assert coordinator.last_update_success
    robot.errors.clear()
    await settle(hass, robot, coordinator)


async def test_update_failed_without_data(hass: HomeAssistant, coordinator, robot) -> None:
    robot.offline = True
    coordinator.data = None
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    robot.offline = False
    coordinator._remote_until = robot.clock.t + 5
    assert await coordinator._async_update_data() is coordinator._state  # remote control has priority
    coordinator._remote_until = 0.0
    await settle(hass, robot, coordinator)
