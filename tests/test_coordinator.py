"""Coordinator: token detection and polling in the dock (0.5.0)."""

from __future__ import annotations

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from pytest_homeassistant.common import MockConfigEntry

from custom_components.viomi_local.const import (
    BIN_WATCH_AFTER_DOCK,
    TOKEN_FAIL_AFTER,
    TOKEN_FAIL_MIN_ATTEMPTS,
)
from custom_components.viomi_local.coordinator import ViomiCoordinator
from custom_components.viomi_local.miio import MiioNoReply, MiioTimeout, MiioTokenError

from .conftest import INFO


@pytest.fixture
def coordinator(hass: HomeAssistant, entry: MockConfigEntry) -> ViomiCoordinator:
    return ViomiCoordinator(hass, entry, dict(INFO))


def test_token_needs_time_and_attempts(coordinator: ViomiCoordinator) -> None:
    no_reply = MiioNoReply("No answer to get_prop")
    step = TOKEN_FAIL_AFTER / (TOKEN_FAIL_MIN_ATTEMPTS - 2)
    for i in range(TOKEN_FAIL_MIN_ATTEMPTS - 1):
        coordinator._check_token(no_reply, 1000 + i * step)  # long enough, but too few attempts
    with pytest.raises(ConfigEntryAuthFailed) as err:
        coordinator._check_token(no_reply, 1000 + TOKEN_FAIL_AFTER + 1)
    assert err.value.translation_key == "token_rejected"


def test_token_offline_resets(coordinator: ViomiCoordinator) -> None:
    coordinator._check_token(MiioTokenError("Checksum mismatch"), 1000)
    assert coordinator._token_suspect_count == 1
    coordinator._check_token(MiioTimeout("No answer from the robot"), 1100)
    assert coordinator._token_suspect_since is None
    assert coordinator._token_suspect_count == 0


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
def test_watch_bin(coordinator: ViomiCoordinator, bin_full, mop_remove, area, docked_at, now, expected) -> None:
    p = coordinator.persisted
    p.bin_full, p.mop_remove, p.area_since_empty = bin_full, mop_remove, area
    coordinator._docked_at = docked_at
    assert coordinator._watch_bin(now) is expected
