"""Entities that all chores share, such as the calendar.

Every chore is its own config entry, but there is only one calendar. One entry
owns the entity. If that entry is unloaded, another entry becomes the owner.
"""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .chore import Chore
from .const import DOMAIN, SENSOR_PLATFORM, SIGNAL_CHORES_UPDATED


class SharedEntity(Entity):
    """An entity that shows all chores."""

    _attr_should_poll = False

    async def async_added_to_hass(self) -> None:
        """Follow the changes of the chores."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CHORES_UPDATED, self._async_chores_updated
            )
        )
        self._async_update_from_chores()

    @callback
    def _async_chores_updated(self) -> None:
        """Show the new due dates."""
        self._async_update_from_chores()
        self.async_write_ha_state()

    @callback
    def _async_update_from_chores(self) -> None:
        """Read the chores."""
        raise NotImplementedError

    @property
    def _chores(self) -> list[Chore]:
        """Return the loaded chores."""
        return list(self.hass.data[DOMAIN][SENSOR_PLATFORM].values())


class SharedEntityOwner:
    """Select the config entry that owns a shared entity."""

    def __init__(
        self, hass: HomeAssistant, platform: str, create: Callable[[], SharedEntity]
    ) -> None:
        """Initialize without an owner."""
        self._hass = hass
        self._platform = platform
        self._create = create
        self._adders: dict[str, AddEntitiesCallback] = {}
        self.entry_id: str | None = None

    @callback
    def async_add_entry(
        self, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
    ) -> None:
        """Add a loaded entry. The first one becomes the owner."""
        self._adders[entry.entry_id] = async_add_entities
        self._async_ensure_owner()

    @callback
    def async_remove_entry(self, entry: ConfigEntry) -> None:
        """Remove an unloaded entry, and select a new owner if necessary."""
        self._adders.pop(entry.entry_id, None)
        if self.entry_id == entry.entry_id:
            self.entry_id = None
            self._async_ensure_owner()

    @callback
    def _async_ensure_owner(self) -> None:
        """Create the entity for the first loaded entry."""
        if self.entry_id is not None or not self._adders:
            return
        self.entry_id, async_add_entities = next(iter(self._adders.items()))
        entity = self._create()
        # Move the registry entry now. Otherwise the settings of the user are
        # removed together with the previous owner.
        registry = er.async_get(self._hass)
        if entity_id := registry.async_get_entity_id(
            self._platform, DOMAIN, entity.unique_id
        ):
            registry.async_update_entity(entity_id, config_entry_id=self.entry_id)
        async_add_entities([entity])
