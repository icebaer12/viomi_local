"""Common base class."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MODEL_NAMES
from .coordinator import ViomiCoordinator


class ViomiEntity(CoordinatorEntity[ViomiCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ViomiCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        did = entry.unique_id
        self._attr_unique_id = f"{did}_{key}"
        info = coordinator.info
        mac = info.get("mac")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(did))},
            # MAC in the device registry: basis for the automatic IP update via DHCP
            connections={(CONNECTION_NETWORK_MAC, format_mac(mac))} if mac else set(),
            name=entry.title,
            manufacturer="Xiaomi / Viomi",
            model=MODEL_NAMES.get(info.get("model"), "Viomi vacuum"),
            model_id=info.get("model"),
            sw_version=info.get("fw_ver"),
            hw_version=coordinator.props.get("hw_info"),
        )

    @property
    def props(self) -> dict:
        return self.coordinator.data.props
