"""Session, dust bin, voice and charge watch logic (logic.py), no Home Assistant needed."""

from __future__ import annotations

from datetime import datetime, timedelta

from custom_components.viomi_local.logic import ChargeWatch, Persisted, Session, Tracker, Voice

T0 = datetime(2026, 1, 5, 10, 0, 0)


def props(rs: int, area: float = 0.0, box: int = 1, **extra) -> dict:
    return {"run_state": rs, "s_area": area, "s_time": int(area), "box_type": box, "mode": 0, **extra}


def run(tracker: Tracker, steps: list[tuple[int, dict]]):
    """steps: (minutes after T0, props); returns the last finished session."""
    finished = None
    for minute, pr in steps:
        f, _dirty = tracker.update(pr, T0 + timedelta(minutes=minute))
        finished = f or finished
    return finished


def test_persisted_roundtrip() -> None:
    p = Persisted(cleanings_today=2, area_since_empty=3.5)
    q = Persisted.from_dict({**p.to_dict(), "unknown_key": 1})
    assert q == p
    assert Persisted.from_dict(None) == Persisted()


def test_session_area() -> None:
    s = Session(started=T0, area_at_start=10.0, last_area=10.0)
    assert not s.is_real()
    s.last_area = 14.0
    assert s.is_real() and s.cleaned_area() == 4.0
    s.last_area = 12.0  # robot reports less later: the cleaned area never drops
    assert s.cleaned_area() == 4.0 and s.is_real()
    r = Session(started=T0, area_at_start=5.0, saw_reset=True)
    assert not r.is_real()
    r.last_area = 2.0
    assert r.is_real() and r.cleaned_area() == 2.0


def test_full_cleaning_counts() -> None:
    p = Persisted()
    t = Tracker(p, 5, 20, 10)
    finished = run(t, [(0, props(5, 7.0)), (1, props(3, 0.0)), (2, props(3, 6.0)),
                       (3, {**props(3, 9.0), "s_area": "bad", "s_time": "x"}), (12, props(3, 12.0)), (13, props(5, 12.0))])
    assert finished["area"] == 12.0 and finished["duration_min"] == 12
    assert p.cleanings_today == 1 and t.cleanings_today(T0) == 1
    assert t.cleanings_today(T0 + timedelta(days=1)) == 0
    assert p.area_since_empty == 12.0 and not p.bin_full and not p.mop_remove


def test_short_run_counts_for_bin_only() -> None:
    p = Persisted()
    t = Tracker(p, 5, 20)
    assert run(t, [(0, props(5, 3.0)), (1, props(3, 0.0)), (2, props(3, 2.5)), (3, props(5, 2.5))]) is None
    assert p.cleanings_today == 0 and p.area_since_empty == 2.5


def test_repositioning_is_not_a_cleaning() -> None:
    p = Persisted()
    t = Tracker(p, 5, 20)
    assert run(t, [(0, props(5, 8.0)), (1, props(3, 8.0)), (2, props(5, 8.0))]) is None
    assert p.area_since_empty == 0.0


def test_remote_control_does_not_start_a_session() -> None:
    t = Tracker(Persisted(), 5, 20)
    t.update({**props(3, 0.0), "mode": 5}, T0)
    assert t.session is None


def test_bin_full_threshold_and_emptying() -> None:
    p = Persisted()
    t = Tracker(p, 5, 20, 10)
    run(t, [(0, props(5, 0.0)), (1, props(3, 0.0)), (20, props(3, 22.0))])
    assert t.area_since_empty_live() == 22.0  # live value during the run
    assert t.cleaning_for_real
    run(t, [(21, props(5, 22.0))])
    assert p.bin_full
    assert t.area_since_empty_live() == 22.0
    _f, dirty = t.update(props(5, 22.0, box=0), T0 + timedelta(minutes=30))  # bin removed
    assert dirty and not p.bin_full and p.area_since_empty == 0.0
    assert not t.bin_emptied()  # nothing to reset any more


def test_combo_bin_threshold_and_mopping() -> None:
    p = Persisted(area_since_empty=12.0)
    t = Tracker(p, 5, 20, 10)
    _f, dirty = t.update(props(5, 0.0, box=3), T0)  # combo bin: smaller threshold
    assert dirty and p.bin_full and t.bin_threshold == 10
    p2 = Persisted()
    t2 = Tracker(p2, 5, 20)
    run(t2, [(0, props(5, 0.0, box=2)), (1, props(3, 0.0, box=2, is_mop=2)), (10, props(7, 8.0, box=2, is_mop=2)),
             (11, props(5, 8.0, box=2, is_mop=2))])
    assert p2.mop_remove and p2.area_since_empty == 0.0  # water tank only: no dust
    p3 = Persisted()
    t3 = Tracker(p3, 5, 20)
    run(t3, [(0, props(5, 0.0, box=0)), (1, props(3, 0.0, box=0)), (2, props(3, 1.0, box=3, is_mop=1)),
             (10, props(3, 8.0, box=3, is_mop=1)), (11, props(5, 8.0, box=3))])
    assert p3.mop_remove and p3.area_since_empty == 8.0


def test_new_day_resets_counter() -> None:
    p = Persisted(cleanings_date="2026-01-04", cleanings_today=3)
    t = Tracker(p, 1, 50)
    run(t, [(0, props(5, 0.0)), (1, props(3, 0.0)), (5, props(3, 4.0)), (6, props(5, 4.0))])
    assert p.cleanings_today == 1 and p.cleanings_date == "2026-01-05"


def test_voice_sync_and_status() -> None:
    p = Persisted()
    v = Voice(p, mute_delay=15)
    assert not v.sync({"v_state": "x"})
    assert v.sync({"v_state": 6}) and p.voice_on and p.voice_volume == 6 and v.status() == "on"
    p.muted_by_us = True
    assert v.status() == "muted_in_dock"
    assert not v.sync({"v_state": 0})  # muted by us: stays "on"
    p.muted_by_us = False
    assert v.sync({"v_state": 0}) and v.status() == "off"
    q = Persisted()
    assert Voice(q).sync({"v_state": 0}) and q.voice_on is False


def test_voice_mute_in_dock() -> None:
    p = Persisted(voice_on=True, mute_in_dock=True)
    v = Voice(p, mute_delay=15)
    docked = {"run_state": 5, "v_state": 7}
    assert v.mute_due_in({"run_state": 3}, 0) is None
    assert v.mute_due_in(docked, 100) == 15
    assert v.wanted_action(docked, False, 105) is None
    assert v.wanted_action(docked, False, 116) == "mute"
    p.muted_by_us = True
    assert v.wanted_action({"run_state": 3, "v_state": 0}, True, 200) == "unmute"
    assert v.wanted_action({"run_state": 4, "v_state": 0}, False, 200) is None
    p.mute_in_dock = False
    assert v.wanted_action({"run_state": 4, "v_state": 0}, False, 210) == "unmute"
    assert v.mute_due_in({"run_state": 5, "v_state": 7}, 220) is None  # muting off
    p.voice_on = False
    assert v.wanted_action(docked, False, 300) is None


def test_charge_watch() -> None:
    w = ChargeWatch()
    assert not w.update({"run_state": 3, "battary_life": 80}, 0)
    assert not w.update({"run_state": 5, "battary_life": 90, "err_state": 0}, 0)
    assert not w.update({"run_state": 5, "battary_life": 90, "err_state": 0}, 300)  # grace period
    assert w.update({"run_state": 5, "battary_life": 90, "err_state": 0}, 1300)
    assert w.problem and w.reason == "not_charging"
    assert w.attributes() == {"reason": "not_charging", "battery_at_dock": 90, "battery_max": 90}
    assert w.update({"run_state": 5, "battary_life": 86, "err_state": 2103}, 1400)
    assert w.reason == "battery_dropping"
    assert w.update({"run_state": 3, "battary_life": 86}, 1500) and not w.problem
    ok = ChargeWatch()
    for t in (0, 700, 1400):
        ok.update({"run_state": 5, "battary_life": 99, "err_state": 0}, t)  # full enough: no alarm
    assert not ok.problem
