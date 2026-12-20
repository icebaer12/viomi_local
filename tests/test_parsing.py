"""Raw data and commands (parsing.py), no Home Assistant needed."""

from __future__ import annotations

import pytest

from custom_components.viomi_local import parsing as p


def test_parse_token() -> None:
    hexed = bytes(range(16)).hex()
    assert p.parse_token(f' "{hexed.upper()}" ') == bytes(range(16))
    assert p.parse_token(":".join(hexed[i:i + 2] for i in range(0, 32, 2))) == bytes(range(16))
    assert p.parse_token("abcdefghijklmnop") == b"abcdefghijklmnop"  # 16 characters: raw token
    with pytest.raises(ValueError):
        p.parse_token("too short")


def test_props_to_dict() -> None:
    values = list(range(len(p.PROPS)))
    assert p.props_to_dict(values)["run_state"] == p.PROPS.index("run_state")
    with pytest.raises(ValueError):
        p.props_to_dict([1, 2])
    with pytest.raises(ValueError):
        p.props_to_dict("x")


@pytest.mark.parametrize(
    ("err", "key"),
    [(503, "dust_bin_missing"), (2103, "none"), (None, "none"), (0, "none"), (999, "unknown_error")],
)
def test_error_key(err, key) -> None:
    assert p.error_key(err) == key
    assert p.is_error(err) is (key != "none")


@pytest.mark.parametrize(
    ("props", "status"),
    [
        ({"run_state": 3, "err_state": 501}, "error"),
        ({"run_state": 3, "mode": 5}, "remote_control"),
        ({"run_state": 5, "err_state": 2103}, "docked_charging"),
        ({"run_state": 5, "err_state": 2105}, "docked_full"),
        ({"run_state": 5, "err_state": 0}, "docked"),
        ({"run_state": 3, "err_state": 2110}, "self_check"),
        ({"run_state": 6, "err_state": 0}, "cleaning"),
        ({"run_state": 4}, "returning"),
        ({"run_state": 2}, "paused"),
        ({"run_state": 0}, "idle"),
        ({"run_state": 1}, "idle"),
        ({"run_state": -1}, "unknown"),
    ],
)
def test_status_key(props, status) -> None:
    assert p.status_key(props) == status


def test_commands() -> None:
    assert p.edge({"mode": 2}) == 2
    assert p.edge({"mode": 5}) == 0
    assert p.cmd_start({"mode": 0}) == ("set_mode_withroom", [0, 1, 0])
    assert p.cmd_clean_rooms({"mode": 2}, [11, 12]) == ("set_mode_withroom", [2, 1, 2, 11, 12])
    assert p.cmd_pause({}) == ("set_mode_withroom", [0, 2, 0])
    assert p.cmd_stop({}) == ("set_mode", [0, 0])


def test_parse_positions() -> None:
    assert p.parse_positions(None) == []
    raw = [1, 2, 0.5, 1, "x", 2, 0, 1, 3.5, -1, 0, 0, 9]  # second point invalid, trailing value ignored
    assert p.parse_positions(raw) == [(1.0, 2.0, 0.5, 1), (3.5, -1.0, 0.0, 0)]


def test_parse_rooms() -> None:
    assert p.parse_rooms(None) == ({}, None)
    schedules = [
        "8_0_64_0_0_0_1_1_11_0_1000000001_2_11_Living_room_12_Kitchen",
        "8_0_64_0_0_0_1_1_11_0_0_1_13",  # room without a name, no map ID
        "8_1_64_0_0_0_1_1_11_0_1000000001_1_14_Active",  # active schedule: ignored
        "8_0_64_0_0_0_1_1_11_0_1000000001_x_15_Bad",  # invalid count
        "8_0_64_0_0_0_1_1_11_0_1000000001_0",  # no rooms
        "short",
    ]
    rooms, map_id = p.parse_rooms(schedules)
    assert rooms == {11: "Living_room", 12: "Kitchen", 13: "Raum 13"}
    assert map_id == 1000000001


def test_consumable_values() -> None:
    assert p.consumable_values(None, {}) == {}
    life = {"main_brush": 360, "side_brush": 180, "filter": 0, "mop": 180}
    out = p.consumable_values([90, 200, 10, "x"], life)
    assert out["main_brush"] == {"used_hours": 90.0, "recommended_hours": 360.0, "remaining_hours": 270.0,
                                 "wear_percent": 25}
    assert out["side_brush"]["remaining_hours"] == 0.0
    assert out["filter"]["wear_percent"] is None
    assert "mop" not in out


def test_state() -> None:
    s = p.ViomiState(props={"run_state": 5, "err_state": 2105})
    assert (s.run_state, s.err_state) == (5, 2105)
