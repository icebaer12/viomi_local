"""Simulated robot that replaces MiioClient in the tests (no network)."""

from __future__ import annotations

import asyncio
import time as _time
from types import SimpleNamespace

from custom_components.viomi_local.miio import MiioDeviceError, MiioTimeout

from .conftest import DEVICE_ID, INFO, MAC

ROOMS_SCHEDULE = "8_0_64_0_0_0_1_1_11_0_424242_3_11_Living room_12_Kitchen_13_Bedroom"


class FakeRobot:
    def __init__(self) -> None:
        self.props = {
            "battary_life": 100, "box_type": 1, "err_state": 2105, "has_map": 1, "has_newmap": 0,
            "hw_info": "1.0.3", "is_charge": 0, "is_mop": 0, "is_work": 1, "light_state": 1, "mode": 0,
            "mop_type": 0, "order_time": "0", "remember_map": 1, "repeat_state": 0, "run_state": 5,
            "s_area": 0.0, "s_time": 0, "start_time": 0, "suction_grade": 1, "sw_info": INFO["fw_ver"],
            "v_state": 7, "water_grade": 12, "zone_data": "0",
        }
        self.info = {**INFO, "mac": MAC}
        self.consumables = [90, 100, 110, 8]
        self.dnd: list | None = [1, 23, 0, 6, 30]
        self.schedules = [ROOMS_SCHEDULE]
        self.curpos: list[tuple[float, float, float, int]] = []
        self.calls: list[tuple[str, list]] = []
        self.errors: dict[str, Exception] = {}  # method -> raised every time
        self.offline = False
        self.accept_start = True
        self.start_err = 0  # err_state after a start (e.g. 2110 self-check, 501 error)
        self.started_rooms: list[int] = []
        self.zones: list[str] = []
        self.point: list | None = None

    # -- what the robot does --------------------------------------------------------------------
    def handle(self, method: str, params: list):
        if self.offline:
            raise MiioTimeout("No answer from the robot")
        self.calls.append((method, list(params or [])))
        if method in self.errors:
            raise self.errors[method]
        p = self.props
        if method == "miIO.info":
            return dict(self.info)
        if method == "get_prop":
            return [p.get(k, 0) for k in params]
        if method == "get_consumables":
            return list(self.consumables)
        if method == "get_notdisturb":
            if self.dnd is None:
                raise MiioDeviceError(method, {"code": -32601, "message": "Method not found."})
            return list(self.dnd)
        if method == "get_ordertime":
            return list(self.schedules)
        if method == "get_curpos":
            return [v for pt in self.curpos for v in pt]
        if method == "set_mode_withroom":
            action = params[1]
            if action == 1 and self.accept_start:
                p.update(run_state=3, err_state=self.start_err, mode=0)
                self.started_rooms = list(params[3:])
            elif action == 2:
                p["run_state"] = 2
            return ["ok"]
        if method == "set_mode":
            if len(params) == 1:  # leave remote control
                p.update(mode=0, run_state=1)
            elif params[0] == 3 and params[1] == 1 and self.zones and self.accept_start:  # zone start/resume
                p.update(mode=3, run_state=3, err_state=self.start_err)
            elif params[0] == 3 and params[1] == 3:  # zone pause
                p["run_state"] = 2
            else:
                p["run_state"] = 0
            return ["ok"]
        if method == "set_uploadmap":
            p.update(suction_grade=3, repeat_state=0)  # like the real robot: zone/spot mode resets settings
            return ["ok"]
        if method == "set_zone":
            assert params[0] == len(params) - 1
            self.zones = list(params[1:])
            return ["ok"]
        if method == "set_pointclean":
            if params[0] == 1 and self.accept_start:
                self.point = list(params[1:])
                p.update(mode=4, run_state=3, err_state=self.start_err)
            elif params[0] == 3:
                p["run_state"] = 2
            elif params[0] == 0:
                p.update(run_state=0)
            return ["ok"]
        if method == "set_charge":
            p["run_state"] = 4
        elif method == "set_suction":
            p["suction_grade" if params[0] <= 3 else "water_grade"] = params[0]
        elif method == "set_mop":
            p["is_mop"] = params[0]
        elif method == "set_repeat":
            p["repeat_state"] = params[0]
        elif method == "set_notdisturb":
            self.dnd = list(params)
        elif method == "set_voice":
            p["v_state"] = params[1] if params[0] else 0
        elif method == "set_direction" and params[0] != 5:
            p.update(mode=5, run_state=3)
        return ["ok"]

    def dock(self, area: float | None = None) -> None:
        self.props.update(run_state=5, err_state=2103, mode=0)
        if area is not None:
            self.props["s_area"] = area

    def methods(self) -> list[str]:
        return [m for m, _p in self.calls]


class FakeClient:
    robot: FakeRobot

    def __init__(self, host, token, timeout: float = 4.0, retries: int = 2) -> None:
        self.host, self.token = host, token
        self.device_id = DEVICE_ID
        self.valid_replies = 0

    def _hello(self) -> None:
        if self.robot.offline:
            raise MiioTimeout("No answer from the robot")

    def send(self, method, params=None, timeout=None, retries=None):
        try:
            result = self.robot.handle(method, params or [])
        except MiioDeviceError:
            self.valid_replies += 1  # an error object is a verified answer, too
            raise
        self.valid_replies += 1
        return result

    def info(self) -> dict:
        return self.robot.handle("miIO.info", [])

    def close(self) -> None:
        pass


class Clock:
    """Monotonic time and sleep of the coordinator, controlled by the test (no real waiting)."""

    def __init__(self) -> None:
        self.t = 10_000.0

    def monotonic(self) -> float:
        return self.t

    async def sleep(self, delay: float) -> None:
        self.t += delay
        await asyncio.sleep(0.001 if delay >= 1 else 0)

    def namespace_time(self) -> SimpleNamespace:
        return SimpleNamespace(monotonic=self.monotonic, perf_counter=_time.perf_counter)

    def namespace_asyncio(self) -> SimpleNamespace:
        return SimpleNamespace(sleep=self.sleep, Task=asyncio.Task)
