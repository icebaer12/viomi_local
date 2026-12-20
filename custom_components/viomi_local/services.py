"""Actions of Viomi Vacuum (Local).

Registered once in async_setup (quality scale rule action-setup), so they exist even while no
robot is loaded. They are entity actions on the vacuum entities of this integration.
"""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components.vacuum import DOMAIN as VACUUM_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, service

from .const import (
    CAL_ACTIONS,
    DOMAIN,
    SERVICE_CALIBRATE_MAP,
    SERVICE_CLEAN_ROOMS,
    SERVICE_MAP_ROOM,
    SERVICE_MEASURE_POSITION,
    SERVICE_REMOTE_CONTROL,
)
from .parsing import DIRECTIONS

REMOTE_COMMANDS = [*DIRECTIONS, "stop", "exit"]


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the entity actions of the integration."""
    actions: list[tuple[str, dict | None, str]] = [
        (SERVICE_CLEAN_ROOMS, {vol.Required("rooms"): vol.All(cv.ensure_list, [cv.string])}, "async_clean_rooms"),
        (SERVICE_REMOTE_CONTROL, {vol.Required("direction"): vol.In(REMOTE_COMMANDS)}, "async_remote_control"),
        (SERVICE_MEASURE_POSITION, None, "async_measure_position"),
        (
            SERVICE_MAP_ROOM,
            {
                vol.Required("x"): vol.Coerce(float),
                vol.Required("y"): vol.Coerce(float),
                vol.Optional("room"): vol.Any(None, cv.string),
            },
            "async_map_room",
        ),
        (
            SERVICE_CALIBRATE_MAP,
            {
                vol.Required("action"): vol.In(CAL_ACTIONS),
                vol.Optional("x"): vol.Coerce(float),
                vol.Optional("y"): vol.Coerce(float),
                vol.Optional("index"): vol.Coerce(int),
            },
            "async_calibrate_map",
        ),
    ]
    for name, schema, func in actions:
        service.async_register_platform_entity_service(
            hass, DOMAIN, name, entity_domain=VACUUM_DOMAIN, schema=schema, func=func
        )
