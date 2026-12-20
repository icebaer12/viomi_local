"""State logic without Home Assistant dependency (testable).

- Sessions: real cleaning vs. repositioning in the dock / remote control
- Cleanings today, area since emptying, bin full
- Voice output incl. "mute when docked"
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from .parsing import (
    ACTIVE_RUN_STATES,
    CLEANING_RUN_STATES,
    SESSION_END_RUN_STATES,
    is_remote,
)


@dataclass
class Persisted:
    """Stored across restarts."""

    cleanings_date: str | None = None
    cleanings_today: int = 0
    area_since_empty: float = 0.0
    bin_full: bool = False
    mop_remove: bool = False  # after mopping: remove the water tank/combo bin together with the pad (prevents leaking)
    voice_on: bool | None = None
    voice_volume: int = 7
    muted_by_us: bool = False
    mute_in_dock: bool = False
    last_cleaning: dict | None = None
    # saved zones and points: {id, name, kind ('zone'|'point'), zones [[x1,y1,x2,y2]], repeats, point [x,y]} in metres
    targets: list[dict] = field(default_factory=list)
    point_target: list[float] | None = None  # last "go to" point (m), for pause/resume

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> Persisted:
        p = cls()
        for key, value in (data or {}).items():
            if hasattr(p, key):
                setattr(p, key, value)
        return p


@dataclass
class Session:
    started: datetime
    area_at_start: float
    saw_reset: bool = False
    last_area: float = 0.0
    last_time: int = 0
    dust_bin: bool = False  # dust bin or combo bin was inserted -> area counts for emptying
    mopped: bool = False  # mopping with water tank/combo bin
    peak_area: float = 0.0  # largest cleaned area seen in this run (the live value never drops)

    def is_real(self) -> bool:
        """Real cleaning: the area was reset and grows, or grows beyond its start value."""
        if self.peak_area > 0.01:  # stays real even if the robot reports a smaller area later
            return True
        if self.saw_reset:
            return self.last_area > 0
        return self.last_area > self.area_at_start + 0.01

    def cleaned_area(self) -> float:
        raw = self.last_area if self.saw_reset else max(self.last_area - self.area_at_start, 0.0)
        self.peak_area = max(self.peak_area, raw)
        return round(self.peak_area, 2)


class Tracker:
    def __init__(
        self, persisted: Persisted, min_minutes: float, bin_threshold: float, combo_threshold: float | None = None
    ) -> None:
        self.p = persisted
        self.min_minutes = min_minutes
        self.threshold_dust = bin_threshold
        self.threshold_combo = bin_threshold if combo_threshold is None else combo_threshold
        self.session: Session | None = None
        self._prev_run_state: int | None = None
        self._prev_box: int | None = None

    @property
    def bin_threshold(self) -> float:
        """Threshold for the bin currently inserted (combo bin: smaller dust compartment)."""
        return self.threshold_combo if self._prev_box == 3 else self.threshold_dust

    # -- Queries --------------------------------------------------------------
    def cleanings_today(self, now: datetime) -> int:
        return self.p.cleanings_today if self.p.cleanings_date == now.date().isoformat() else 0

    def area_since_empty_live(self) -> float:
        """Area since emptying incl. the running cleaning (stored only at the end)."""
        s = self.session
        live = s.cleaned_area() if self.cleaning_for_real and s is not None and s.dust_bin else 0.0
        return round(self.p.area_since_empty + live, 2)

    @property
    def cleaning_for_real(self) -> bool:
        return self.session is not None and self.session.is_real()

    # -- Actions ----------------------------------------------------------------
    def bin_emptied(self) -> bool:
        changed = self.p.bin_full or self.p.area_since_empty > 0 or self.p.mop_remove
        self.p.bin_full = False
        self.p.area_since_empty = 0.0
        self.p.mop_remove = False
        return changed

    def update(self, props: dict, now: datetime) -> tuple[dict | None, bool]:
        """Process a poll. Returns (finished cleaning, saving needed)."""
        dirty = False
        rs = props.get("run_state")
        try:
            area = float(props.get("s_area") or 0)
        except (TypeError, ValueError):
            area = 0.0
        remote = is_remote(props)

        # bin removed -> emptied
        box = props.get("box_type")
        if box == 0 and self._prev_box not in (0, None):
            dirty |= self.bin_emptied()
        self._prev_box = box
        # threshold depends on the bin (e.g. switch to the combo bin or a changed option)
        if box in (1, 3) and not self.p.bin_full and self.p.area_since_empty >= self.bin_threshold:
            self.p.bin_full = True
            dirty = True

        finished = None
        if self.session is None:
            if rs in CLEANING_RUN_STATES and not remote and self._prev_run_state not in ACTIVE_RUN_STATES:
                self.session = Session(started=now, area_at_start=area, last_area=area,
                                       dust_bin=box in (1, 3),
                                       mopped=box in (2, 3) and props.get("is_mop") in (1, 2))
                if area == 0:
                    self.session.saw_reset = True
        else:
            s = self.session
            if area == 0:
                s.saw_reset = True
            if box in (1, 3):
                s.dust_bin = True
            if box in (2, 3) and props.get("is_mop") in (1, 2):
                s.mopped = True
            s.last_area = area
            try:
                s.last_time = int(props.get("s_time") or 0)
            except (TypeError, ValueError):
                pass
            if rs in SESSION_END_RUN_STATES:
                before = self.p.area_since_empty
                finished = self._finish(s, now)
                dirty |= finished is not None or self.p.area_since_empty != before
                self.session = None
        self._prev_run_state = rs
        return finished, dirty

    def _finish(self, s: Session, now: datetime) -> dict | None:
        minutes = (now - s.started).total_seconds() / 60
        if not s.is_real():
            return None
        area = s.cleaned_area()
        # every run with real area growth collected dust, also a short one below the minimum duration
        # (otherwise "area since emptied" would drop back at its end); with the water tank only
        # (mopping only) no dust is collected
        if s.dust_bin:
            self.p.area_since_empty = round(self.p.area_since_empty + area, 2)
            if self.p.area_since_empty >= self.bin_threshold:
                self.p.bin_full = True
        if minutes < self.min_minutes:
            return None  # too short to count as a cleaning
        today = now.date().isoformat()
        if self.p.cleanings_date != today:
            self.p.cleanings_date, self.p.cleanings_today = today, 0
        self.p.cleanings_today += 1
        if s.mopped:
            self.p.mop_remove = True
        self.p.last_cleaning = {
            "started": s.started.isoformat(),
            "ended": now.isoformat(),
            "area": area,
            "duration_min": s.last_time,
            "wall_minutes": round(minutes, 1),
        }
        return dict(self.p.last_cleaning)


class Voice:
    """Voice output: desired state + automatic muting in the dock."""

    def __init__(self, persisted: Persisted, mute_delay: float = 0.0) -> None:
        self.p = persisted
        self.mute_delay = mute_delay
        self._docked_since: float | None = None  # monotonic, first poll with run_state 5

    def sync(self, props: dict) -> bool:
        """Apply the robot's state (e.g. changes from the app). Returns 'changed'."""
        v = props.get("v_state")
        if not isinstance(v, int):
            return False
        before = (self.p.voice_on, self.p.voice_volume, self.p.muted_by_us)
        if self.p.voice_on is None:
            self.p.voice_on = v > 0
            self.p.voice_volume = v or self.p.voice_volume
        if v > 0:
            self.p.voice_on, self.p.voice_volume, self.p.muted_by_us = True, v, False
        elif not self.p.muted_by_us:
            self.p.voice_on = False
        return before != (self.p.voice_on, self.p.voice_volume, self.p.muted_by_us)

    def mute_due_in(self, props: dict, now: float) -> float | None:
        """Seconds until muting in the dock (0 = now), None = nothing scheduled."""
        rs = props.get("run_state")
        if rs != 5:
            self._docked_since = None
            return None
        if self._docked_since is None:
            self._docked_since = now
        v = props.get("v_state")
        if not (self.p.voice_on and self.p.mute_in_dock and isinstance(v, int) and v > 0):
            return None
        return max(0.0, self._docked_since + self.mute_delay - now)

    def wanted_action(self, props: dict, cleaning_for_real: bool, now: float = 0.0) -> str | None:
        """'mute' or 'unmute' if the integration should step in."""
        due = self.mute_due_in(props, now)
        if not self.p.voice_on:
            return None
        rs = props.get("run_state")
        # mute in the dock only after the delay: the docking announcement still plays
        if due == 0:
            return "mute"
        # unmute only while really cleaning (not on the way back, to avoid flapping)
        if self.p.muted_by_us and ((cleaning_for_real and rs in CLEANING_RUN_STATES) or not self.p.mute_in_dock):
            return "unmute"
        return None

    def status(self) -> str:
        """What the robot is actually doing: on, off or muted_in_dock."""
        if not self.p.voice_on:
            return "off"
        return "muted_in_dock" if self.p.muted_by_us else "on"


# -- Charge watch in the dock ----------------------------------------------------------------
CHARGING_ERR = 2103  # "charging" (the only reliable charging indicator)
FULL_ERR = 2105  # "fully charged"
CHARGE_GRACE_S = 600  # report nothing for this long after docking (start of charging, repositioning)
CHARGE_DROP = 3  # battery dropped by this many percentage points in the dock -> problem
CHARGE_LOW = 95  # below this the robot must charge in the dock


class ChargeWatch:
    """Report when the robot is docked but not charging or the battery drops.

    Typical cause: dirty or misaligned charging contacts; the battery then drains in the dock
    until the robot switches off. Reported after CHARGE_GRACE_S in the dock if
    - the battery is below CHARGE_LOW % and dropped CHARGE_DROP points below its maximum since
      docking (even if the robot reports "charging"), or
    - it is below CHARGE_LOW % and the robot reports neither "charging" nor "fully charged".
    """

    def __init__(self) -> None:
        self.docked_since: float | None = None
        self.battery_at_dock: int | None = None
        self.battery_max: int | None = None
        self.not_charging_since: float | None = None
        self.reason: str | None = None

    @property
    def problem(self) -> bool:
        return self.reason is not None

    def update(self, props: dict, now: float) -> bool:
        """New state -> True if the result changed."""
        before = self.reason
        rs, bat, err = props.get("run_state"), props.get("battary_life"), props.get("err_state")
        if rs != 5 or not isinstance(bat, int):
            self.docked_since = self.battery_at_dock = self.battery_max = self.not_charging_since = None
            self.reason = None
            return before is not None
        if self.docked_since is None:
            self.docked_since, self.battery_at_dock, self.battery_max = now, bat, bat
        self.battery_max = max(self.battery_max or bat, bat)
        charging = err in (CHARGING_ERR, FULL_ERR)
        if charging or bat >= CHARGE_LOW:
            self.not_charging_since = None
        elif self.not_charging_since is None:
            self.not_charging_since = now
        reason = None
        if now - self.docked_since >= CHARGE_GRACE_S:
            if self.battery_max - bat >= CHARGE_DROP and bat < CHARGE_LOW:  # 100 -> 97 during trickle charging is normal
                reason = "battery_dropping"
            elif self.not_charging_since is not None and now - self.not_charging_since >= CHARGE_GRACE_S:
                reason = "not_charging"
        self.reason = reason
        return reason != before

    def attributes(self) -> dict:
        return {"reason": self.reason, "battery_at_dock": self.battery_at_dock, "battery_max": self.battery_max}
