"""Viomi Vacuum (Local): local integration for the Mi Robot Vacuum-Mop P (viomi.vacuum.v8)."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_HOST, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import CARD_URL, DOMAIN, OBSOLETE_OPTIONS, TOKEN_FAIL_AFTER, VERSION
from .coordinator import ViomiConfigEntry, ViomiCoordinator, async_close_reauth
from .miio import MiioClient, MiioError, MiioNoReply, MiioTokenError
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# entry_id -> since when the robot answers hello but not the requests during setup (wrong token?)
_TOKEN_SUSPECT: dict[str, float] = {}

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.IMAGE, Platform.NUMBER,
    Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.VACUUM,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the cards once, independent of config entries."""
    async_setup_services(hass)
    path = Path(__file__).parent / "frontend" / "viomi-cards.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> bool:
    """1.1 -> 1.2: the polling intervals are fixed, drop their options."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        options = {k: v for k, v in entry.options.items() if k not in OBSOLETE_OPTIONS}
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
        _LOGGER.debug("Migrated config entry to version 1.2")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> bool:
    start = time.monotonic()
    probe = MiioClient(entry.data[CONF_HOST], bytes.fromhex(entry.data[CONF_TOKEN]))
    try:
        info = await hass.async_add_executor_job(probe.info)
    except (MiioNoReply, MiioTokenError) as err:
        # reachable, but the requests are not answered: after a while ask for the token, but keep trying
        # (the robot may just hang; the request is withdrawn as soon as it answers)
        since = _TOKEN_SUSPECT.setdefault(entry.entry_id, time.monotonic())
        if time.monotonic() - since >= TOKEN_FAIL_AFTER:
            entry.async_start_reauth(hass)  # does nothing while a request is already open
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="no_reply") from err
    except MiioError as err:
        _TOKEN_SUSPECT.pop(entry.entry_id, None)
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="not_reachable",
        ) from err
    finally:
        await hass.async_add_executor_job(probe.close)
    _TOKEN_SUSPECT.pop(entry.entry_id, None)
    async_close_reauth(hass, entry)

    coordinator = ViomiCoordinator(hass, entry, info)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _LOGGER.debug("Viomi Vacuum (Local) %s set up in %.2f s (firmware %s)",
                  VERSION, time.monotonic() - start, info.get("fw_ver"))

    # HA itself reloads after options changes (OptionsFlowWithReload) and IP changes (reconfigure/DHCP)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> None:
    """Delete stored counters, trails and the map image when the integration is removed."""
    _TOKEN_SUSPECT.pop(entry.entry_id, None)
    for key in (f"{DOMAIN}.{entry.entry_id}", f"{DOMAIN}.{entry.entry_id}.map"):
        await Store(hass, 1, key).async_remove()
    folder = Path(hass.config.path(".storage", DOMAIN, entry.entry_id))
    await hass.async_add_executor_job(shutil.rmtree, folder, True)
