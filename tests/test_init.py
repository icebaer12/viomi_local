"""Tests of setup, actions, migration and removal."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components import viomi_local
from custom_components.viomi_local import async_migrate_entry
from custom_components.viomi_local.const import DOMAIN, TOKEN_FAIL_AFTER
from custom_components.viomi_local.miio import MiioNoReply, MiioTimeout

from .conftest import DEVICE_ID, HOST, TOKEN

ACTIONS = {"clean_rooms", "remote_control", "measure_position", "map_room", "calibrate_map"}


async def test_actions_and_card_registered_without_entry(hass: HomeAssistant, mock_dependencies: MagicMock) -> None:
    """Actions exist as soon as the integration is loaded (quality scale rule action-setup)."""
    assert await async_setup_component(hass, DOMAIN, {})
    assert ACTIONS <= set(hass.services.async_services_for_domain(DOMAIN))
    hass.http.async_register_static_paths.assert_awaited_once()
    assert mock_dependencies.call_args.args[1].startswith("/viomi_local/viomi-cards.js?v=")


async def test_setup_retry_when_unreachable(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Robot not reachable: setup is retried and the message contains no address."""
    client = MagicMock()
    client.info.side_effect = MiioTimeout("No answer from the robot")
    with patch("custom_components.viomi_local.MiioClient", return_value=client):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert HOST not in (entry.reason or "")
    client.close.assert_called()


async def test_migration_drops_polling_options(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=str(DEVICE_ID),
        data={CONF_HOST: HOST, CONF_TOKEN: TOKEN},
        options={"scan_interval_active": 5, "scan_interval_docked": 30, "bin_threshold_m2": 25.0},
        version=1,
        minor_version=1,
    )
    entry.add_to_hass(hass)
    assert await async_migrate_entry(hass, entry)
    assert entry.minor_version == 2
    assert entry.options == {"bin_threshold_m2": 25.0}


async def test_migration_refuses_newer_major_version(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST, CONF_TOKEN: TOKEN}, version=2)
    entry.add_to_hass(hass)
    assert not await async_migrate_entry(hass, entry)


async def test_setup_wrong_token_asks_for_token_after_a_while(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Reachable but no answer: retry first, ask for the token after TOKEN_FAIL_AFTER."""
    client = MagicMock()
    client.info.side_effect = MiioNoReply("No answer to miIO.info")
    with patch("custom_components.viomi_local.MiioClient", return_value=client):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert entry.entry_id in viomi_local._TOKEN_SUSPECT

        viomi_local._TOKEN_SUSPECT[entry.entry_id] -= TOKEN_FAIL_AFTER + 1
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert any(f["context"]["source"] == "reauth" for f in flows)
    assert entry.entry_id not in viomi_local._TOKEN_SUSPECT
