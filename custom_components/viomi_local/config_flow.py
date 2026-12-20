"""Setup from the UI: IP address and token."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, selector
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .const import (
    CONF_BIN_THRESHOLD,
    CONF_BIN_THRESHOLD_COMBO,
    CONF_MIN_CLEANING_MIN,
    CONF_REMOTE_AUTO_RETURN,
    CONF_REMOTE_RETURN_DELAY,
    CONF_CHARGE_WATCH,
    CONF_MUTE_DELAY,
    DEFAULT_CHARGE_WATCH,
    DEFAULT_BIN_THRESHOLD,
    DEFAULT_BIN_THRESHOLD_COMBO,
    DEFAULT_LIFETIMES,
    DEFAULT_MIN_CLEANING_MIN,
    DEFAULT_REMOTE_AUTO_RETURN,
    DEFAULT_REMOTE_RETURN_DELAY,
    DEFAULT_MUTE_DELAY,
    DOMAIN,
    OBSOLETE_OPTIONS,
    LIFETIME_OPTIONS,
    SUPPORTED_MODELS,
    UNTESTED_MODELS,
    default_name,
)
from .miio import MiioClient, MiioError, MiioTimeout
from .parsing import parse_token

_LOGGER = logging.getLogger(__name__)


async def _validate(hass: HomeAssistant, host: str, token: bytes) -> tuple[int, dict]:
    client = MiioClient(host, token)

    def _run() -> tuple[int, dict]:
        try:
            try:
                client._hello()  # noqa: SLF001 - first check whether the device answers at all
            except MiioError as err:
                raise CannotConnect from err
            try:
                info = client.info()
            except (MiioTimeout, MiioError) as err:
                # answers hello but not encrypted requests: wrong token
                raise InvalidToken from err
            return client.device_id, info
        finally:
            client.close()

    return await hass.async_add_executor_job(_run)


async def _hello_device_id(hass: HomeAssistant, host: str) -> int:
    """Read the device ID via hello (unencrypted, no token needed)."""
    client = MiioClient(host, bytes(16), timeout=2.0, retries=1)

    def _run() -> int:
        try:
            client._hello()  # noqa: SLF001
            return client.device_id
        finally:
            client.close()

    return await hass.async_add_executor_job(_run)


def _token_field(required: bool) -> dict:
    sel = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
    return {(vol.Required(CONF_TOKEN) if required else vol.Optional(CONF_TOKEN)): sel}


def _has_mac(hass: HomeAssistant, entry_id: str, mac: str) -> bool:
    """Does a device with this MAC belong to this config entry?"""
    reg = dr.async_get(hass)
    conn = (dr.CONNECTION_NETWORK_MAC, mac)
    if hasattr(reg, "async_get_device_by_connection"):  # HA 2026.12 and later
        return reg.async_get_device_by_connection(conn, entry_id) is not None
    device = reg.async_get_device(connections={conn})  # older versions
    return device is not None and entry_id in device.config_entries


class ViomiConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 2
    _new_entry: tuple[str, dict[str, str]]

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                token = parse_token(user_input[CONF_TOKEN])
            except ValueError:
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                try:
                    did, info = await _validate(self.hass, host, token)
                except CannotConnect:
                    errors["base"] = "cannot_connect"
                except InvalidToken:
                    errors["base"] = "invalid_token"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Unexpected error during setup")
                    errors["base"] = "unknown"
                else:
                    model = info.get("model")
                    if model not in SUPPORTED_MODELS:
                        errors["base"] = "unsupported_model"
                    else:
                        await self.async_set_unique_id(str(did))
                        self._abort_if_unique_id_configured(
                            updates={CONF_HOST: host, CONF_TOKEN: token.hex()}
                        )
                        self._new_entry = (model, {CONF_HOST: host, CONF_TOKEN: token.hex()})
                        if model in UNTESTED_MODELS:
                            return await self.async_step_untested_model()
                        return self.async_create_entry(title=default_name(model), data=self._new_entry[1])

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                **_token_field(required=True),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    async def async_step_untested_model(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Same command set as the verified model, but not tested yet: set up after a note."""
        model, data = self._new_entry
        if user_input is not None:
            return self.async_create_entry(title=default_name(model), data=data)
        return self.async_show_form(step_id="untested_model", data_schema=vol.Schema({}),
                                    description_placeholders={"model": model})

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the IP address (and the token if needed) of a configured robot."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            raw_token = (user_input.get(CONF_TOKEN) or "").strip()
            try:
                token = parse_token(raw_token) if raw_token else bytes.fromhex(entry.data[CONF_TOKEN])
            except ValueError:
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                try:
                    did, info = await _validate(self.hass, host, token)
                except CannotConnect:
                    errors["base"] = "cannot_connect"
                except InvalidToken:
                    errors["base"] = "invalid_token"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Unexpected error during reconfiguration")
                    errors["base"] = "unknown"
                else:
                    if info.get("model") not in SUPPORTED_MODELS:
                        errors["base"] = "unsupported_model"
                    else:
                        await self.async_set_unique_id(str(did))
                        self._abort_if_unique_id_mismatch(reason="wrong_device")
                        return self.async_update_reload_and_abort(
                            entry, data_updates={CONF_HOST: host, CONF_TOKEN: token.hex()}
                        )

        schema = vol.Schema({vol.Required(CONF_HOST): str, **_token_field(required=False)})
        suggested = {CONF_HOST: (user_input or {}).get(CONF_HOST, entry.data[CONF_HOST])}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            description_placeholders={"name": entry.title, "host": entry.data[CONF_HOST]},
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The robot answers but rejects the token (e.g. after a reset or pairing it again)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                token = parse_token(user_input[CONF_TOKEN])
            except ValueError:
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                try:
                    did, info = await _validate(self.hass, entry.data[CONF_HOST], token)
                except CannotConnect:
                    errors["base"] = "cannot_connect"
                except InvalidToken:
                    errors["base"] = "invalid_token"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Unexpected error while checking the new token")
                    errors["base"] = "unknown"
                else:
                    if info.get("model") not in SUPPORTED_MODELS:
                        errors["base"] = "unsupported_model"
                    else:
                        await self.async_set_unique_id(str(did))
                        self._abort_if_unique_id_mismatch(reason="wrong_device")
                        return self.async_update_reload_and_abort(
                            entry, data_updates={CONF_TOKEN: token.hex()})

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(_token_field(required=True)),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """Apply the new IP of a known robot automatically (DHCP discovery by MAC)."""
        mac = dr.format_mac(discovery_info.macaddress)
        host = discovery_info.ip
        entry = next((e for e in self._async_current_entries(include_ignore=False)
                      if _has_mac(self.hass, e.entry_id, mac)), None)
        if entry is None:
            return self.async_abort(reason="not_supported")
        if entry.data.get(CONF_HOST) == host:
            return self.async_abort(reason="already_configured")
        # cross-check: is it really the same robot answering at the new IP?
        try:
            did = await _hello_device_id(self.hass, host)
        except (MiioError, OSError):
            return self.async_abort(reason="cannot_connect")
        if str(did) != entry.unique_id:
            return self.async_abort(reason="wrong_device")
        _LOGGER.info("New IP address of a configured robot detected via DHCP, applying it")
        return self.async_update_reload_and_abort(
            entry, data_updates={CONF_HOST: host}, reason="already_configured")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ViomiOptionsFlow()


def _num(minimum: float, maximum: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX))


CONF_BACKGROUND = "background"
CONF_KEEP_CALIBRATION = "keep_calibration"
CONF_REMOVE_BACKGROUND = "remove_background"
CONF_HIDE_GREY = "hide_grey"


class ViomiOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["settings", "map"])

    async def async_step_map(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Upload a screenshot of the map from the app (applied immediately, no reload)."""
        errors: dict[str, str] = {}
        coordinator = getattr(self.config_entry, "runtime_data", None)
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        if user_input is not None:
            file_id = user_input.get(CONF_BACKGROUND)
            if user_input.get(CONF_REMOVE_BACKGROUND):
                await coordinator.async_set_background(None)
                return self.async_abort(reason="background_removed")
            hide = bool(user_input.get(CONF_HIDE_GREY, True))
            if file_id:
                try:
                    data = await self.hass.async_add_executor_job(_read_upload, self.hass, file_id)
                    await coordinator.async_set_background(
                        data, bool(user_input.get(CONF_KEEP_CALIBRATION, True)), hide)
                except ValueError as err:
                    errors[CONF_BACKGROUND] = str(err) if str(err) in ("invalid_image", "too_large", "no_map_area") else "invalid_image"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Could not apply the map image")
                    errors["base"] = "unknown"
                else:
                    return self.async_abort(reason="background_saved")
            elif coordinator.map.background is not None:
                if hide != (coordinator.map.background_meta or {}).get("hide_grey", True):
                    await coordinator.async_set_hide_grey(hide)
                return self.async_abort(reason="background_saved")
            else:
                errors[CONF_BACKGROUND] = "no_file"
        has_bg = coordinator.map.background is not None
        hide_now = (coordinator.map.background_meta or {}).get("hide_grey", True)
        fields: dict = {
            vol.Optional(CONF_BACKGROUND): selector.FileSelector(
                selector.FileSelectorConfig(accept="image/png,image/jpeg,image/webp")),
        }
        fields[vol.Required(CONF_HIDE_GREY, default=hide_now)] = selector.BooleanSelector()
        if has_bg:
            fields[vol.Required(CONF_KEEP_CALIBRATION, default=True)] = selector.BooleanSelector()
            fields[vol.Required(CONF_REMOVE_BACKGROUND, default=False)] = selector.BooleanSelector()
        cal = coordinator.map.info(coordinator.docked)["calibration"]
        return self.async_show_form(
            step_id="map", data_schema=vol.Schema(fields), errors=errors,
            description_placeholders={
                "status": _map_status(self.hass, has_bg, cal),
            })

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={**{k: v for k, v in self.config_entry.options.items() if k not in OBSOLETE_OPTIONS}, **user_input})
        o = self.config_entry.options
        fields: dict = {
            vol.Required(CONF_MIN_CLEANING_MIN, default=o.get(CONF_MIN_CLEANING_MIN, DEFAULT_MIN_CLEANING_MIN)): _num(1, 60, 1, "min"),
            vol.Required(CONF_BIN_THRESHOLD, default=o.get(CONF_BIN_THRESHOLD, DEFAULT_BIN_THRESHOLD)): _num(0.5, 200, 0.5, "m²"),
            vol.Required(CONF_BIN_THRESHOLD_COMBO, default=o.get(CONF_BIN_THRESHOLD_COMBO, DEFAULT_BIN_THRESHOLD_COMBO)): _num(0.5, 200, 0.5, "m²"),
        }
        fields[vol.Required(CONF_MUTE_DELAY, default=o.get(CONF_MUTE_DELAY, DEFAULT_MUTE_DELAY))] = _num(0, 120, 1, "s")
        fields[vol.Required(CONF_CHARGE_WATCH, default=o.get(CONF_CHARGE_WATCH, DEFAULT_CHARGE_WATCH))] = selector.BooleanSelector()
        fields[vol.Required(CONF_REMOTE_AUTO_RETURN, default=o.get(CONF_REMOTE_AUTO_RETURN, DEFAULT_REMOTE_AUTO_RETURN))] = selector.BooleanSelector()
        fields[vol.Required(CONF_REMOTE_RETURN_DELAY, default=o.get(CONF_REMOTE_RETURN_DELAY, DEFAULT_REMOTE_RETURN_DELAY))] = _num(10, 1800, 5, "s")
        for key, opt in LIFETIME_OPTIONS.items():
            fields[vol.Required(opt, default=o.get(opt, DEFAULT_LIFETIMES[key]))] = _num(10, 2000, 10, "h")
        return self.async_show_form(step_id="settings", data_schema=vol.Schema(fields))


def _read_upload(hass: HomeAssistant, file_id: str) -> bytes:
    """Executor: read the uploaded file (HA deletes it afterwards)."""
    from homeassistant.components.file_upload import process_uploaded_file

    with process_uploaded_file(hass, file_id) as path:
        return path.read_bytes()


def _map_status(hass: HomeAssistant, has_bg: bool, cal: dict) -> str:
    de = (hass.config.language or "en").startswith("de")
    if not has_bg:
        return "Noch kein Kartenbild." if de else "No map image yet."
    n = len(cal.get("points", []))
    if "error_cm" in cal:
        return (f"Kartenbild vorhanden, kalibriert mit {n} Punkten (Abweichung {cal['error_cm']} cm)." if de
                else f"Map image present, calibrated with {n} points (deviation {cal['error_cm']} cm).")
    return (f"Kartenbild vorhanden, noch nicht kalibriert ({n} von mindestens 2 Punkten)." if de
            else f"Map image present, not calibrated yet ({n} of at least 2 points).")


class CannotConnect(Exception):
    """No answer to hello."""


class InvalidToken(Exception):
    """Hello ok, encrypted request fails."""
