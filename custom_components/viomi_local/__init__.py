"""Viomi Vacuum (Local): local integration for the Mi Robot Vacuum-Mop P (viomi.vacuum.v8)."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_HOST, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.storage import Store

from .const import CARD_URL, DOMAIN, VERSION
from .coordinator import ViomiConfigEntry, ViomiCoordinator
from .miio import MiioClient, MiioError
from .restart_issue import async_init as async_init_restart_check

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.IMAGE, Platform.NUMBER,
    Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.VACUUM,
]


async def _register_card(hass: HomeAssistant) -> None:
    """Provide the cards (Viomi Map, Viomi Remote) once and load them in all dashboards."""
    key = f"{DOMAIN}_card_registered"
    if hass.data.get(key):
        return
    path = Path(__file__).parent / "frontend" / "viomi-cards.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
    hass.data[key] = True


async def async_setup_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> bool:
    await async_init_restart_check(hass)
    probe = MiioClient(entry.data[CONF_HOST], bytes.fromhex(entry.data[CONF_TOKEN]))
    try:
        info = await hass.async_add_executor_job(probe.info)
    except MiioError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="not_reachable",
        ) from err
    finally:
        await hass.async_add_executor_job(probe.close)

    coordinator = ViomiCoordinator(hass, entry, info)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await _register_card(hass)
    _LOGGER.debug("Viomi Vacuum (Local) %s set up (firmware %s)", VERSION, info.get("fw_ver"))

    # HA itself reloads after options changes (OptionsFlowWithReload) and IP changes (reconfigure/DHCP)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ViomiConfigEntry) -> None:
    """Delete stored counters, trails and the map image when the integration is removed."""
    for key in (f"{DOMAIN}.{entry.entry_id}", f"{DOMAIN}.{entry.entry_id}.map"):
        await Store(hass, 1, key).async_remove()
    folder = Path(hass.config.path(".storage", DOMAIN, entry.entry_id))
    await hass.async_add_executor_job(shutil.rmtree, folder, True)
