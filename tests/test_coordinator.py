"""Coordinator: token detection and polling in the dock (0.5.0)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.viomi_local.const import (
    BIN_WATCH_AFTER_DOCK,
    TOKEN_FAIL_AFTER,
    TOKEN_FAIL_AFTER_ACTIVE,
    TOKEN_FAIL_MIN_ATTEMPTS,
)
from custom_components.viomi_local.coordinator import ViomiCoordinator
from custom_components.viomi_local.miio import MiioNoReply, MiioTimeout, MiioTokenError
from custom_components.viomi_local.parsing import ViomiState

from .conftest import INFO


@pytest.fixture
def bare(hass: HomeAssistant, entry: MockConfigEntry) -> ViomiCoordinator:
    return ViomiCoordinator(hass, entry, dict(INFO))


def suspect(c: ViomiCoordinator, exc: Exception, start: float, duration: float, attempts: int = 10) -> bool:
    """Let every poll fail for a while; returns whether a new token was requested."""
    with patch.object(c.config_entry, "async_start_reauth") as start_reauth:
        for i in range(attempts):
            c._check_token(exc, start + duration * i / (attempts - 1))
    return start_reauth.called


def test_token_needs_time_and_attempts(bare: ViomiCoordinator) -> None:
    no_reply = MiioNoReply("No answer to get_prop")
    assert not suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER - 1)  # many attempts, not long enough
    bare._reset_token_suspicion()
    assert not suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER + 1, TOKEN_FAIL_MIN_ATTEMPTS - 1)  # too few
    bare._reset_token_suspicion()
    assert suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER + 1)


@pytest.mark.parametrize("run_state", [2, 3, 4])
def test_token_silence_while_away_waits_longer(bare: ViomiCoordinator, run_state: int) -> None:
    """A robot that hangs while cleaning is as silent as one with a wrong token (issue #4)."""
    bare.data = ViomiState(props={"run_state": run_state})
    no_reply = MiioNoReply("No answer to get_prop")
    assert not suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER_ACTIVE - 1, 50)
    bare._reset_token_suspicion()
    assert suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER_ACTIVE + 1, 50)


def test_token_mismatch_while_away_does_not_wait_longer(bare: ViomiCoordinator) -> None:
    bare.data = ViomiState(props={"run_state": 3})
    assert suspect(bare, MiioTokenError("Checksum mismatch"), 1000, TOKEN_FAIL_AFTER + 1)


def test_token_any_verified_answer_resets(bare: ViomiCoordinator) -> None:
    no_reply = MiioNoReply("No answer to get_prop")
    assert not suspect(bare, no_reply, 1000, TOKEN_FAIL_AFTER - 1)
    bare.client.valid_replies += 1  # e.g. a position or a command was answered
    assert not suspect(bare, no_reply, 1000 + TOKEN_FAIL_AFTER, TOKEN_FAIL_AFTER - 1)


def test_token_offline_resets(bare: ViomiCoordinator) -> None:
    bare._check_token(MiioTokenError("Checksum mismatch"), 1000)
    assert bare._token_suspect_count == 1 and bare._token_refuted
    bare._check_token(MiioTimeout("No answer from the robot"), 1100)
    assert bare._token_suspect_since is None
    assert bare._token_suspect_count == 0 and not bare._token_refuted


@pytest.mark.parametrize(
    ("bin_full", "mop_remove", "area", "docked_at", "now", "expected"),
    [
        (False, False, 20.0, None, 5000, False),  # docking time unknown (restart in the dock)
        (False, False, 20.0, 5000, 5060, True),  # just docked with area to empty
        (False, False, 20.0, 5000, 5000 + BIN_WATCH_AFTER_DOCK + 1, False),  # later
        (False, False, 0.0, 5000, 5060, False),  # bin empty
        (True, False, 0.0, None, 99999, True),  # bin full
        (False, True, 0.0, None, 99999, True),  # water tank hint
    ],
)
def test_watch_bin(bare: ViomiCoordinator, bin_full, mop_remove, area, docked_at, now, expected) -> None:
    p = bare.persisted
    p.bin_full, p.mop_remove, p.area_since_empty = bin_full, mop_remove, area
    bare._docked_at = docked_at
    assert bare._watch_bin(now) is expected
