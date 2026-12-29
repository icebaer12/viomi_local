"""Tests of the config flow, the reconfigure and DHCP steps and the options flow (100 % of config_flow.py)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from pytest_homeassistant.common import MockConfigEntry

from custom_components.viomi_local import config_flow as cf
from custom_components.viomi_local.const import DOMAIN
from custom_components.viomi_local.miio import MiioError, MiioTimeout

from .conftest import DEVICE_ID, HOST, HOST_NEW, INFO, MAC, TOKEN

FILE_ID = "4f7d6c1e-2b3a-4c5d-8e9f-0a1b2c3d4e5f"  # the file selector only accepts UUIDs

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


# -- user step ----------------------------------------------------------------------------------

async def test_user_flow(hass: HomeAssistant, mock_validate: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST} ", CONF_TOKEN: TOKEN.upper()}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Viomi V8"
    assert result["data"] == {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    assert result["result"].unique_id == str(DEVICE_ID)
    assert result["result"].minor_version == 2


async def test_user_flow_untested_model(hass: HomeAssistant, mock_validate: AsyncMock) -> None:
    """A model with the same commands but not tested yet: note first, then the entry."""
    mock_validate.return_value = (DEVICE_ID, {**INFO, "model": "viomi.vacuum.v6"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "untested_model"
    assert result["description_placeholders"] == {"model": "viomi.vacuum.v6"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Viomi V6"
    assert result["data"] == {CONF_HOST: HOST, CONF_TOKEN: TOKEN}


async def test_user_flow_confirmed_v7(hass: HomeAssistant, mock_validate: AsyncMock) -> None:
    """Confirmed by a user (issue #4): set up without the note."""
    mock_validate.return_value = (DEVICE_ID, {**INFO, "model": "viomi.vacuum.v7"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Viomi V7"


@pytest.mark.parametrize(
    ("side_effect", "return_value", "errors"),
    [
        (cf.CannotConnect, None, {"base": "cannot_connect"}),
        (cf.InvalidToken, None, {"base": "invalid_token"}),
        (RuntimeError, None, {"base": "unknown"}),
        (None, (DEVICE_ID, {"model": "viomi.vacuum.v18"}), {"base": "unsupported_model"}),
    ],
)
async def test_user_flow_errors_recover(
    hass: HomeAssistant, mock_validate: AsyncMock, side_effect, return_value, errors
) -> None:
    """Every error is shown, and the flow finishes once the problem is gone."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    mock_validate.side_effect = side_effect
    if return_value is not None:
        mock_validate.return_value = return_value
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    mock_validate.side_effect = None
    mock_validate.return_value = (DEVICE_ID, dict(INFO))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_invalid_token_format(hass: HomeAssistant, mock_validate: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "not-a-token"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TOKEN: "invalid_token_format"}
    mock_validate.assert_not_called()

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    """The same robot (device ID) is not added twice; a new IP is taken over."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST_NEW, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST_NEW


# -- reconfigure --------------------------------------------------------------------------------

async def test_reconfigure_keeps_token(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST_NEW})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST_NEW, CONF_TOKEN: TOKEN}
    assert mock_validate.call_args.args[2] == bytes.fromhex(TOKEN)


async def test_reconfigure_new_token(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    new_token = bytes(range(16, 32)).hex()  # second dummy token
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: new_token}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_TOKEN] == new_token


@pytest.mark.parametrize(
    ("side_effect", "return_value", "errors"),
    [
        (cf.CannotConnect, None, {"base": "cannot_connect"}),
        (cf.InvalidToken, None, {"base": "invalid_token"}),
        (RuntimeError, None, {"base": "unknown"}),
        (None, (DEVICE_ID, {"model": "viomi.vacuum.v18"}), {"base": "unsupported_model"}),
    ],
)
async def test_reconfigure_errors_recover(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock, side_effect, return_value, errors
) -> None:
    """A wrong address keeps the old one; the flow finishes once the robot answers."""
    result = await entry.start_reconfigure_flow(hass)
    mock_validate.side_effect = side_effect
    if return_value is not None:
        mock_validate.return_value = return_value
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST_NEW})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    assert entry.data[CONF_HOST] == HOST

    mock_validate.side_effect = None
    mock_validate.return_value = (DEVICE_ID, dict(INFO))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST_NEW})
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_invalid_token_format(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "xyz"}
    )
    assert result["errors"] == {CONF_TOKEN: "invalid_token_format"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_wrong_device(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    mock_validate.return_value = (DEVICE_ID + 1, dict(INFO))
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST_NEW})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data[CONF_HOST] == HOST


# -- reauthentication -------------------------------------------------------------------------

async def test_reauth(hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock) -> None:
    new_token = bytes(range(32, 48)).hex()
    result = await entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: new_token})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {CONF_HOST: HOST, CONF_TOKEN: new_token}
    assert mock_validate.call_args.args[1] == HOST


@pytest.mark.parametrize(
    ("side_effect", "return_value", "errors"),
    [
        (cf.CannotConnect, None, {"base": "cannot_connect"}),
        (cf.InvalidToken, None, {"base": "invalid_token"}),
        (RuntimeError, None, {"base": "unknown"}),
        (None, (DEVICE_ID, {"model": "viomi.vacuum.v18"}), {"base": "unsupported_model"}),
    ],
)
async def test_reauth_errors_recover(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock, side_effect, return_value, errors
) -> None:
    result = await entry.start_reauth_flow(hass)
    mock_validate.side_effect = side_effect
    if return_value is not None:
        mock_validate.return_value = return_value
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    mock_validate.side_effect = None
    mock_validate.return_value = (DEVICE_ID, dict(INFO))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["reason"] == "reauth_successful"


async def test_reauth_invalid_token_format(
    hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock
) -> None:
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "abc"})
    assert result["errors"] == {CONF_TOKEN: "invalid_token_format"}
    mock_validate.assert_not_called()


async def test_reauth_wrong_device(hass: HomeAssistant, entry: MockConfigEntry, mock_validate: AsyncMock) -> None:
    mock_validate.return_value = (DEVICE_ID + 1, dict(INFO))
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data[CONF_TOKEN] == TOKEN


# -- DHCP -------------------------------------------------------------------------------------

def _dhcp(ip: str) -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname="robot", macaddress=MAC.replace(":", ""))


def _register_device(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, MAC)},
        identifiers={(DOMAIN, str(DEVICE_ID))},
    )


async def test_dhcp_updates_ip(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    _register_device(hass, entry)
    with patch.object(cf, "_hello_device_id", AsyncMock(return_value=DEVICE_ID)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_DHCP}, data=_dhcp(HOST_NEW)
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST_NEW


async def test_dhcp_unknown_device(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=_dhcp(HOST_NEW)
    )
    assert result["reason"] == "not_supported"


async def test_dhcp_same_ip(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    _register_device(hass, entry)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=_dhcp(HOST)
    )
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST


@pytest.mark.parametrize(
    ("hello", "reason"),
    [
        (AsyncMock(side_effect=MiioTimeout("no answer")), "cannot_connect"),
        (AsyncMock(side_effect=OSError("unreachable")), "cannot_connect"),
        (AsyncMock(return_value=DEVICE_ID + 1), "wrong_device"),
    ],
)
async def test_dhcp_rejected(hass: HomeAssistant, entry: MockConfigEntry, hello, reason) -> None:
    _register_device(hass, entry)
    with patch.object(cf, "_hello_device_id", hello):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_DHCP}, data=_dhcp(HOST_NEW)
        )
    assert result["reason"] == reason
    assert entry.data[CONF_HOST] == HOST


async def test_has_mac_fallback_for_older_registry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Device registries before HA 2026.12 have no async_get_device_by_connection."""
    device = SimpleNamespace(config_entries={entry.entry_id})
    old = SimpleNamespace(async_get_device=MagicMock(return_value=device))
    with patch.object(cf.dr, "async_get", return_value=old):
        assert cf._has_mac(hass, entry.entry_id, MAC)
        old.async_get_device.return_value = None
        assert not cf._has_mac(hass, entry.entry_id, MAC)


# -- helpers that talk to the robot ------------------------------------------------------------

class FakeClient:
    """Stand-in for MiioClient."""

    hello_error: Exception | None = None
    info_error: Exception | None = None

    def __init__(self, host, token, timeout=4.0, retries=2) -> None:
        self.device_id = DEVICE_ID
        self.closed = False

    def _hello(self) -> None:
        if self.hello_error:
            raise self.hello_error

    def info(self) -> dict:
        if self.info_error:
            raise self.info_error
        return dict(INFO)

    def close(self) -> None:
        self.closed = True


async def test_validate(hass: HomeAssistant) -> None:
    with patch.object(cf, "MiioClient", FakeClient):
        FakeClient.hello_error = FakeClient.info_error = None
        assert await cf._validate(hass, HOST, bytes.fromhex(TOKEN)) == (DEVICE_ID, INFO)
        FakeClient.hello_error = MiioTimeout("no answer")
        with pytest.raises(cf.CannotConnect):
            await cf._validate(hass, HOST, bytes.fromhex(TOKEN))
        FakeClient.hello_error, FakeClient.info_error = None, MiioError("checksum")
        with pytest.raises(cf.InvalidToken):
            await cf._validate(hass, HOST, bytes.fromhex(TOKEN))
        FakeClient.info_error = None
        assert await cf._hello_device_id(hass, HOST) == DEVICE_ID


# -- options: settings -------------------------------------------------------------------------

async def test_options_settings(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(
        entry, options={"scan_interval_active": 5, "bin_threshold_m2": 20.0}
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "settings"
    assert "scan_interval_active" not in {str(k) for k in result["data_schema"].schema}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "min_cleaning_minutes": 5, "bin_threshold_m2": 25.0, "bin_threshold_combo_m2": 15.0,
            "mute_in_dock_delay": 15, "dock_charge_watch": True, "remote_auto_return": True,
            "remote_return_delay": 60, "life_main_brush": 300, "life_side_brush": 200,
            "life_filter": 150, "life_mop": 180,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "scan_interval_active" not in entry.options
    assert entry.options["bin_threshold_m2"] == 25.0


# -- options: map image ------------------------------------------------------------------------

def _coordinator(background: bool, hide_grey: bool = True, calibration: dict | None = None) -> MagicMock:
    c = MagicMock()
    c.docked = True
    c.map.background = object() if background else None
    c.map.background_meta = {"hide_grey": hide_grey} if background else None
    c.map.info.return_value = {"calibration": calibration or {"points": []}}
    c.async_set_background = AsyncMock()
    c.async_set_hide_grey = AsyncMock()
    return c


async def _open_map(hass: HomeAssistant, entry: MockConfigEntry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "map"})


async def test_options_map_not_loaded(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await _open_map(hass, entry)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"


async def test_options_map_upload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.runtime_data = c = _coordinator(background=False)
    result = await _open_map(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["status"] == "No map image yet."
    with patch.object(cf, "_read_upload", return_value=b"png"):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"background": FILE_ID, "hide_grey": False}
        )
    assert result["reason"] == "background_saved"
    c.async_set_background.assert_awaited_once_with(b"png", True, False)


@pytest.mark.parametrize(
    ("error", "errors"),
    [
        (ValueError("invalid_image"), {"background": "invalid_image"}),
        (ValueError("too_large"), {"background": "too_large"}),
        (ValueError("no_map_area"), {"background": "no_map_area"}),
        (ValueError("something else"), {"background": "invalid_image"}),
        (RuntimeError("broken"), {"base": "unknown"}),
    ],
)
async def test_options_map_upload_errors(hass: HomeAssistant, entry: MockConfigEntry, error, errors) -> None:
    entry.runtime_data = c = _coordinator(background=False)
    c.async_set_background.side_effect = error
    result = await _open_map(hass, entry)
    with patch.object(cf, "_read_upload", return_value=b"png"):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"background": FILE_ID, "hide_grey": True}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    c.async_set_background.side_effect = None
    with patch.object(cf, "_read_upload", return_value=b"png"):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"background": FILE_ID, "hide_grey": True}
        )
    assert result["reason"] == "background_saved"


async def test_options_map_no_file(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.runtime_data = _coordinator(background=False)
    result = await _open_map(hass, entry)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"hide_grey": True})
    assert result["errors"] == {"background": "no_file"}


@pytest.mark.parametrize(("hide_before", "hide_after", "calls"), [(True, False, 1), (True, True, 0)])
async def test_options_map_hide_grey(
    hass: HomeAssistant, entry: MockConfigEntry, hide_before, hide_after, calls
) -> None:
    entry.runtime_data = c = _coordinator(background=True, hide_grey=hide_before,
                                          calibration={"points": [[1, 2], [3, 4], [5, 6]], "error_cm": 6.4})
    result = await _open_map(hass, entry)
    assert {"keep_calibration", "remove_background"} <= {str(k) for k in result["data_schema"].schema}
    assert result["description_placeholders"]["status"] == (
        "Map image present, calibrated with 3 points (deviation 6.4 cm).")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"hide_grey": hide_after, "keep_calibration": True, "remove_background": False}
    )
    assert result["reason"] == "background_saved"
    assert c.async_set_hide_grey.await_count == calls


async def test_options_map_remove(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.runtime_data = c = _coordinator(background=True)
    result = await _open_map(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"hide_grey": True, "keep_calibration": True, "remove_background": True}
    )
    assert result["reason"] == "background_removed"
    c.async_set_background.assert_awaited_once_with(None)


async def test_map_status_texts(hass: HomeAssistant) -> None:
    hass.config.language = "de"
    assert cf._map_status(hass, False, {}) == "Noch kein Kartenbild."
    assert "kalibriert mit 2 Punkten" in cf._map_status(hass, True, {"points": [1, 2], "error_cm": 3})
    assert "noch nicht kalibriert (1 von" in cf._map_status(hass, True, {"points": [1]})
    hass.config.language = "en"
    assert "not calibrated yet (0 of" in cf._map_status(hass, True, {})


async def test_read_upload(hass: HomeAssistant, tmp_path: Path) -> None:
    file = tmp_path / "upload.png"
    file.write_bytes(b"image-bytes")

    class _Ctx:
        def __enter__(self):
            return file

        def __exit__(self, *exc):
            return False

    with patch("homeassistant.components.file_upload.process_uploaded_file", return_value=_Ctx()):
        assert cf._read_upload(hass, FILE_ID) == b"image-bytes"
