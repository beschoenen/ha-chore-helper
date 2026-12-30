"""Custom integration to manage household chores with Home Assistant.

For more details about this integration, please refer to
https://github.com/bmcclure/ha-chore-helper
"""

from __future__ import annotations

import homeassistant.helpers.config_validation as cv
import homeassistant.util.dt as dt_util
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID, ENTITY_MATCH_ALL, ENTITY_MATCH_NONE
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_extract_entity_ids
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from . import const, helpers
from .calendar import ChoreCalendar
from .chore import Chore
from .const import LOGGER
from .shared import SharedEntityOwner
from .todo import ChoreTodoList

PLATFORMS: list[str] = [
    const.SENSOR_PLATFORM,
    const.CALENDAR_PLATFORM,
    const.TODO_PLATFORM,
]

# This integration is configured through the UI only.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(const.DOMAIN)

COMPLETE_NOW_SCHEMA = cv.make_entity_service_schema(
    {vol.Optional(const.ATTR_LAST_COMPLETED): cv.datetime}
)

UPDATE_STATE_SCHEMA = cv.make_entity_service_schema({})

ADD_DATE_SCHEMA = cv.make_entity_service_schema(
    {vol.Required(const.CONF_DATE): cv.date}
)

REMOVE_DATE_SCHEMA = cv.make_entity_service_schema(
    {vol.Optional(const.CONF_DATE): cv.date}
)

OFFSET_DATE_SCHEMA = cv.make_entity_service_schema(
    {
        vol.Optional(const.CONF_DATE): cv.date,
        vol.Required(const.CONF_OFFSET): vol.All(
            vol.Coerce(int), vol.Range(min=-31, max=31)
        ),
    }
)


async def _async_get_chores(call: ServiceCall) -> list[Chore]:
    """Get the chores in the target of a service call.

    A target such as an area can also contain other entities. These are ignored,
    but an entity that is named in the call must be a chore.
    """
    chores: dict[str, Chore] = call.hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
    named = call.data.get(CONF_ENTITY_ID, [])
    if named == ENTITY_MATCH_ALL:
        return list(chores.values())
    if named == ENTITY_MATCH_NONE:
        named = []
    unknown = [
        entity_id
        for entity_id in named
        if entity_id not in chores and not entity_id.startswith("group.")
    ]
    if unknown:
        raise ServiceValidationError(f"Not a loaded chore: {', '.join(unknown)}")
    entity_ids = await async_extract_entity_ids(call)
    return [chore for entity_id, chore in chores.items() if entity_id in entity_ids]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up platform - register services, initialize data structure."""

    async def handle_add_date(call: ServiceCall) -> None:
        """Handle the add_date service call."""
        for chore in await _async_get_chores(call):
            await chore.add_date(call.data[const.CONF_DATE])

    async def handle_remove_date(call: ServiceCall) -> None:
        """Handle the remove_date service call."""
        for chore in await _async_get_chores(call):
            await chore.remove_date(call.data.get(const.CONF_DATE))

    async def handle_offset_date(call: ServiceCall) -> None:
        """Handle the offset_date service call."""
        for chore in await _async_get_chores(call):
            await chore.offset_date(
                call.data[const.CONF_OFFSET], call.data.get(const.CONF_DATE)
            )

    async def handle_update_state(call: ServiceCall) -> None:
        """Handle the update_state service call."""
        for chore in await _async_get_chores(call):
            await chore.async_refresh()

    async def handle_complete_chore(call: ServiceCall) -> None:
        """Handle the complete_chore service call."""
        last_completed = call.data.get(const.ATTR_LAST_COMPLETED, helpers.now())
        for chore in await _async_get_chores(call):
            await chore.complete(dt_util.as_local(last_completed))

    hass.data.setdefault(const.DOMAIN, {})
    hass.data[const.DOMAIN].setdefault(const.SENSOR_PLATFORM, {})
    hass.data[const.DOMAIN].setdefault(
        const.SHARED_ENTITIES,
        {
            platform: SharedEntityOwner(hass, platform, create)
            for platform, create in (
                (const.CALENDAR_PLATFORM, ChoreCalendar),
                (const.TODO_PLATFORM, ChoreTodoList),
            )
        },
    )
    hass.services.async_register(
        const.DOMAIN,
        "complete",
        handle_complete_chore,
        schema=COMPLETE_NOW_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN,
        "update_state",
        handle_update_state,
        schema=UPDATE_STATE_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN, "add_date", handle_add_date, schema=ADD_DATE_SCHEMA
    )
    hass.services.async_register(
        const.DOMAIN,
        "remove_date",
        handle_remove_date,
        schema=REMOVE_DATE_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN, "offset_date", handle_offset_date, schema=OFFSET_DATE_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up this integration using UI."""
    LOGGER.debug(
        "Setting %s (%s) from ConfigFlow",
        config_entry.title,
        config_entry.options[const.CONF_FREQUENCY],
    )
    # No update listener is registered here on purpose: the options flow
    # reloads the entry itself (see ChoreHelperConfigFlowHandler), and Home
    # Assistant rejects the combination of the two.
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Unload a config entry - required for the entry to be reloadable."""
    if not await hass.config_entries.async_unload_platforms(config_entry, PLATFORMS):
        return False
    for owner in hass.data[const.DOMAIN][const.SHARED_ENTITIES].values():
        owner.async_remove_entry(config_entry)
    return True
