"""Diagnostics support for Chore Helper."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    entities = hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
    # UI-created entries keep their config in options, so unique_id is only
    # present in data for legacy entries - fall back to the entry_id.
    unique_id = entry.data.get("unique_id", entry.entry_id)
    entity_data = next(
        (entity for entity in entities.values() if entity.unique_id == unique_id), None
    )
    data: dict[str, Any] = {"config_entry": entry.as_dict()}
    if entity_data is not None:
        data["entity_id"] = entity_data.entity_id
        data["state"] = entity_data.state
        data["attributes"] = entity_data.extra_state_attributes
    return data
