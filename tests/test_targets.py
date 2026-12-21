"""Zone cleaning, "go to", saved zones and points with their buttons."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.viomi_local import diagnostics
from custom_components.viomi_local.const import DOMAIN
from custom_components.viomi_local.miio import MiioTimeout

from .conftest import DEVICE_ID
from .test_integration import VACUUM, call, eid, obj, refresh, settle

KITCHEN = [[-1.0, 0.5, 0.8, 2.0]]


def commands(robot):
    """Commands sent to the robot, without the reads of the background polling."""
    return [c for c in robot.calls if not c[0].startswith("get_")]


def target_entity(hass: HomeAssistant, coordinator, name: str) -> str | None:
    target = next(t for t in coordinator.persisted.targets if t["name"] == name)
    return er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{DEVICE_ID}_target_{target['id']}")


async def test_clean_zone_pause_resume_stop(hass: HomeAssistant, coordinator, robot) -> None:
    robot.props.update(suction_grade=0, repeat_state=1)
    await refresh(hass, coordinator)
    await call(hass, DOMAIN, "clean_zone", VACUUM, zones=KITCHEN, repeats=2)
    # the settings reset by set_uploadmap are sent back, unchanged ones are not
    assert robot.props["suction_grade"] == 0 and robot.props["repeat_state"] == 1
    assert ("set_suction", [0]) in robot.calls and ("set_mop", [0]) not in robot.calls
    assert ("set_uploadmap", [1]) in robot.calls
    assert robot.zones == ["0_0_-1.0_2.0_-1.0_0.5_0.8_0.5_0.8_2.0", "1_0_-1.0_2.0_-1.0_0.5_0.8_0.5_0.8_2.0"]
    await refresh(hass, coordinator)
    assert hass.states.get(eid(hass, "sensor", "status")).state == "zone_cleaning"
    assert hass.states.get(VACUUM).state == "cleaning"
    await call(hass, "vacuum", "pause", VACUUM)
    assert commands(robot)[-1] == ("set_mode", [3, 3])
    await refresh(hass, coordinator)
    await call(hass, "vacuum", "start", VACUUM)  # resumes the zone, not the whole home
    assert ("set_mode", [3, 1]) == commands(robot)[-1]
    await refresh(hass, coordinator)
    await call(hass, "vacuum", "stop", VACUUM)
    assert commands(robot)[-1] == ("set_mode", [3, 0])
    await settle(hass, robot, coordinator)


async def test_clean_spot_pause_resume_stop(hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot) -> None:
    await call(hass, DOMAIN, "clean_spot_at", VACUUM, x=1.234, y=-0.5)
    assert ("set_uploadmap", [0]) in robot.calls
    assert robot.point == [1.23, -0.5]
    await refresh(hass, coordinator)
    assert hass.states.get(eid(hass, "sensor", "status")).state == "spot_cleaning"
    await call(hass, "vacuum", "pause", VACUUM)
    assert commands(robot)[-1] == ("set_pointclean", [3, 1.23, -0.5])
    # the target survives a restart: start resumes the "go to"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    await call(hass, "vacuum", "start", VACUUM)
    assert ("set_pointclean", [1, 1.23, -0.5]) == commands(robot)[-1]
    await refresh(hass, coordinator)
    await call(hass, "vacuum", "stop", VACUUM)
    assert commands(robot)[-1] == ("set_pointclean", [0, 0, 0])
    await settle(hass, robot, coordinator)


async def test_restore_when_settings_cannot_be_read(hass: HomeAssistant, coordinator, robot) -> None:
    real = robot.handle

    def no_read(method, params):
        if method == "get_prop" and params == ["suction_grade", "water_grade", "is_mop", "repeat_state"]:
            raise MiioTimeout("x")
        return real(method, params)

    robot.handle = no_read
    await call(hass, DOMAIN, "clean_spot_at", VACUUM, x=1, y=1)
    sent = [c for c in robot.calls if c[0] in ("set_suction", "set_mop", "set_repeat")]
    assert len(sent) == 4  # all four sent back blindly
    robot.handle = real
    await settle(hass, robot, coordinator)


async def test_passes_per_zone_and_millimetres(hass: HomeAssistant, coordinator, robot) -> None:
    await call(hass, DOMAIN, "clean_zone", VACUUM, zones=[[0, 0, 1000, 1000, 1], [2000, 0, 3000, 1000]],
               repeats=3, coordinates="robot_mm")
    assert len(robot.zones) == 4  # 1 + 3 (default for the zone without its own value)
    assert robot.zones[0] == "0_0_0.0_1.0_0.0_0.0_1.0_0.0_1.0_1.0" and robot.zones[1].startswith("1_0_2.0_")
    await settle(hass, robot, coordinator)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "clean_zone", VACUUM, zones=[[0, 0, 1, 1, 3]] * 4)
    assert err.value.translation_key == "too_many_zones"
    with pytest.raises(ServiceValidationError) as err:
        await coordinator.async_clean_zones([[0, 0, 1, 1, 4]], 1, "robot")
    assert err.value.translation_key == "zone_invalid"


async def test_outside_rooms(hass: HomeAssistant, coordinator, robot) -> None:
    with patch.object(type(coordinator.map), "touches_rooms", return_value=False):
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, DOMAIN, "clean_zone", VACUUM, zones=KITCHEN)
        assert err.value.translation_key == "zone_outside_rooms"
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, DOMAIN, "clean_spot_at", VACUUM, x=1, y=1)
        assert err.value.translation_key == "spot_outside_rooms"
    assert not robot.zones and robot.point is None


async def test_zone_saved_before_per_zone_passes(hass: HomeAssistant, coordinator, robot) -> None:
    """Zones saved with 0.6.0 test versions: four numbers and one "repeats" for all."""
    coordinator.persisted.targets.append({"id": "old1", "name": "Old", "kind": "zone",
                                          "zones": [[0, 0, 1, 1], [2, 0, 3, 1]], "repeats": 2})
    attrs = obj(hass, "image", eid(hass, "image", "map"))._build_attributes({})  # noqa: SLF001
    old = attrs["targets"][0]
    assert old["zone_passes"] == [2, 2] and old["zones_m"] == [[0, 0, 1, 1, 2], [2, 0, 3, 1, 2]]
    await coordinator.async_run_target("old1")
    assert len(robot.zones) == 4
    await settle(hass, robot, coordinator)


async def test_zone_errors(hass: HomeAssistant, coordinator, robot) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "clean_zone", VACUUM, zones=[[0, 0, 0.5, 2]])  # 50 cm < 60 cm
    assert err.value.translation_key == "zone_too_small"
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "clean_zone", VACUUM, zones=KITCHEN * 4, repeats=3)
    assert err.value.translation_key == "too_many_zones"
    for zones in ([[1, 2, 3]], []):
        with pytest.raises(ServiceValidationError) as err:
            await coordinator.async_clean_zones(zones, 1, "robot")
        assert err.value.translation_key == "zone_invalid"
    # map pixels without a map that knows metres <-> pixels
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "clean_spot_at", VACUUM, x=10, y=10, coordinates="map")
    assert err.value.translation_key == "map_not_calibrated"
    # the robot does not start
    robot.accept_start = False
    with pytest.raises(HomeAssistantError) as err:
        await call(hass, DOMAIN, "clean_zone", VACUUM, zones=KITCHEN)
    assert err.value.translation_key == "start_not_accepted"
    robot.accept_start = True
    # mopping without water tank
    robot.props.update(is_mop=1, box_type=1)
    await refresh(hass, coordinator)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "clean_spot_at", VACUUM, x=1, y=1)
    assert err.value.translation_key == "water_tank_missing"
    await settle(hass, robot, coordinator)


async def test_map_coordinates(hass: HomeAssistant, coordinator, robot) -> None:
    """Pixels of the map image (here the trail map without screenshot) are converted to metres."""
    c = coordinator
    c.map.position = (0.0, 0.0, 0.0)
    c.map.dock_hint = (3.0, 2.0)
    c.map.version += 1
    x0, y0 = c.map.m_to_px([(0.5, 0.5)])[0]
    x1, y1 = c.map.m_to_px([(2.0, 1.5)])[0]
    await call(hass, DOMAIN, "save_target", VACUUM, name="Corner", zones=[[x0, y0, x1, y1]], coordinates="map")
    await call(hass, DOMAIN, "save_target", VACUUM, name="Table", x=x1, y=y1, coordinates="map")
    assert c.persisted.targets[1]["point"] == [2.0, 1.5]
    await hass.async_block_till_done(wait_background_tasks=True)
    attrs = obj(hass, "image", eid(hass, "image", "map"))._build_attributes({})  # noqa: SLF001
    assert attrs["zones_available"] is True
    zone, point = attrs["targets"]
    assert zone["kind"] == "zone" and len(zone["zones"][0]) == 4 and zone["zones_m"] == [[0.5, 0.5, 2.0, 1.5, 1]]
    assert point["point"] == [round(x1, 1), round(y1, 1)] and point["point_m"] == [2.0, 1.5]
    await call(hass, DOMAIN, "clean_zone", VACUUM, zones=[[x0, y0, x1, y1]], coordinates="map")
    assert robot.zones == ["0_0_0.5_1.5_0.5_0.5_2.0_0.5_2.0_1.5"]
    await settle(hass, robot, c)
    c.map.position = None
    c.map.dock_hint = None
    c.map.grid = type(c.map.grid)()
    c.map.version += 1
    attrs = obj(hass, "image", eid(hass, "image", "map"))._build_attributes({})  # noqa: SLF001
    assert attrs["zones_available"] is False and attrs["targets"][1]["point"] is None


async def test_saved_targets_and_buttons(hass: HomeAssistant, entry: MockConfigEntry, coordinator, robot) -> None:
    c = coordinator
    registry = er.async_get(hass)
    await call(hass, DOMAIN, "save_target", VACUUM, name="Kitchen counter", zones=KITCHEN, repeats=2)
    await hass.async_block_till_done()
    zone_button = target_entity(hass, c, "Kitchen counter")
    assert zone_button and hass.states.get(zone_button) is not None
    assert registry.async_get(zone_button).translation_key == "clean_zone"
    # same name overwrites, the button stays
    await call(hass, DOMAIN, "save_target", VACUUM, name="kitchen counter", zones=[[0, 0, 1, 1]])
    await hass.async_block_till_done()
    assert len(c.persisted.targets) == 1 and target_entity(hass, c, "kitchen counter") == zone_button
    await call(hass, DOMAIN, "save_target", VACUUM, name="Table", x=1.5, y=-0.8)
    await hass.async_block_till_done()
    point_button = target_entity(hass, c, "Table")
    assert registry.async_get(point_button).translation_key == "clean_spot"

    await call(hass, "button", "press", zone_button)
    assert robot.zones == ["0_0_0.0_1.0_0.0_0.0_1.0_0.0_1.0_1.0"]
    await settle(hass, robot, c)
    await call(hass, "button", "press", point_button)
    assert robot.point == [1.5, -0.8]
    await settle(hass, robot, c)

    for kwargs, key in (
        ({"name": "Table", "zones": KITCHEN}, "name_in_use"),
        ({"name": "Nothing"}, "target_required"),
        ({"name": "   ", "x": 1, "y": 1}, "name_required"),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, DOMAIN, "save_target", VACUUM, **kwargs)
        assert err.value.translation_key == key
    with patch("custom_components.viomi_local.coordinator.MAX_TARGETS", 2):
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, DOMAIN, "save_target", VACUUM, name="Third", x=0, y=0)
        assert err.value.translation_key == "too_many_targets"
    with pytest.raises(ServiceValidationError) as err:
        await c.async_run_target("missing")
    assert err.value.translation_key == "unknown_target"

    diag = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    assert diag["persisted"]["saved_zones"] == 1 and diag["persisted"]["saved_points"] == 1
    assert diag["model_verified"] is True
    assert "Table" not in str(diag) and "1.5" not in str(diag["persisted"])

    # saved across a restart, buttons come back
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert [t["name"] for t in c.persisted.targets] == ["kitchen counter", "Table"]
    assert hass.states.get(point_button) is not None

    # deleting removes the button
    await call(hass, DOMAIN, "delete_target", VACUUM, name="TABLE")
    await hass.async_block_till_done()
    assert registry.async_get(point_button) is None
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, DOMAIN, "delete_target", VACUUM, name="Table")
    assert err.value.translation_key == "unknown_target"
    # an orphaned button of a target deleted while the entry was not loaded is cleaned up at the next start
    registry.async_get_or_create("button", DOMAIN, f"{DEVICE_ID}_target_gone", config_entry=entry)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("button", DOMAIN, f"{DEVICE_ID}_target_gone") is None
    await settle(hass, robot, entry.runtime_data)
