"""Fixtures for the Viomi Vacuum (Local) tests.

All addresses, tokens and IDs are made up: IPs from the documentation range (RFC 5737),
dummy tokens built at runtime and a locally administered MAC address. No recordings of a real robot.
"""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# habluetooth removed util.recover_adapter, which pytest-homeassistant still patches in every test
# (not used by this integration). Provide it until the test package catches up.
try:
    import habluetooth.util as _hb_util

    if not hasattr(_hb_util, "recover_adapter"):
        _hb_util.recover_adapter = lambda *args, **kwargs: None
except ImportError:  # pragma: no cover
    pass


from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.viomi_local.const import DOMAIN

HOST = "192.0.2.10"
HOST_NEW = "192.0.2.11"
TOKEN = bytes(range(16)).hex()  # dummy token 000102…0f, built at runtime
DEVICE_ID = 1234567
INFO = {"model": "viomi.vacuum.v8", "fw_ver": "3.5.3_0017", "hw_ver": "Linux"}
# locally administered MAC address, built at runtime
MAC = ":".join(["02"] + ["00"] * 4 + ["01"])


@pytest.fixture(autouse=True)
def mock_dependencies(hass: HomeAssistant) -> Generator[MagicMock]:
    """Treat http, frontend and file_upload as loaded; the integration only registers its card there."""
    for component in ("http", "frontend", "file_upload"):
        hass.config.components.add(component)
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch("custom_components.viomi_local.add_extra_js_url") as add_js:
        yield add_js


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Do not set up the robot when a flow creates or reloads an entry."""
    with patch("custom_components.viomi_local.async_setup_entry", return_value=True) as setup:
        yield setup


@pytest.fixture
def mock_validate() -> Generator[AsyncMock]:
    """The robot answers with a supported model."""
    with patch(
        "custom_components.viomi_local.config_flow._validate",
        AsyncMock(return_value=(DEVICE_ID, dict(INFO))),
    ) as validate:
        yield validate


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """A configured robot."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Viomi V8",
        unique_id=str(DEVICE_ID),
        data={CONF_HOST: HOST, CONF_TOKEN: TOKEN},
        version=1,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    return entry


# -- simulated robot -----------------------------------------------------------------------------
@pytest.fixture
def robot(monkeypatch: pytest.MonkeyPatch):
    """Replace the miIO client by a simulated robot; the coordinator's clock is controlled by the test."""
    from custom_components.viomi_local import coordinator as coordinator_module

    from .fake_robot import Clock, FakeClient, FakeRobot

    r = FakeRobot()
    FakeClient.robot = r
    clock = Clock()
    r.clock = clock
    monkeypatch.setattr("custom_components.viomi_local.MiioClient", FakeClient)
    monkeypatch.setattr(coordinator_module, "MiioClient", FakeClient)
    monkeypatch.setattr(coordinator_module, "time", clock.namespace_time())
    monkeypatch.setattr(coordinator_module, "asyncio", clock.namespace_asyncio())
    return r


@pytest.fixture
async def coordinator(hass: HomeAssistant, entry: MockConfigEntry, robot):
    """Set up the integration with the simulated robot and return the coordinator."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Map saving and the automatic return use timers that may still be scheduled at the end of a test."""
    return True


@pytest.fixture
def expected_lingering_tasks() -> bool:
    return True
