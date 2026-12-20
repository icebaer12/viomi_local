"""Repair issue "restart required" as soon as new integration files are on disk."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .codecheck import CodeWatcher
from .const import DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)
ISSUE_ID = "restart_required"
_KEY = f"{DOMAIN}_code_watcher"


async def async_init(hass: HomeAssistant) -> None:
    """Once per HA start: remember the state of the loaded code (kept when the integration reloads)."""
    if _KEY in hass.data:
        return
    hass.data[_KEY] = await hass.async_add_executor_job(CodeWatcher, Path(__file__).parent)
    ir.async_delete_issue(hass, DOMAIN, ISSUE_ID)


async def async_check(hass: HomeAssistant) -> None:
    """Called with every poll; costs only a few os.stat calls as long as nothing changes."""
    watcher: CodeWatcher | None = hass.data.get(_KEY)
    if watcher is None:
        return
    try:
        result = await hass.async_add_executor_job(watcher.check)
    except OSError:
        return  # e.g. while the folder is being replaced; the next run checks again
    if result is None:
        return
    if result:
        _LOGGER.info("New files of %s %s found, running version %s: restart required",
                     DOMAIN, watcher.version, VERSION)
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_ID,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_ID,
            translation_placeholders={"running": VERSION, "installed": watcher.version or "?"},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_ID)
