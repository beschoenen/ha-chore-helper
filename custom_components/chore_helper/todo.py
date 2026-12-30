"""Chore Helper to-do list."""

from __future__ import annotations

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import helpers
from .const import DOMAIN, SHARED_ENTITIES, SHARED_NAME, TODO_PLATFORM
from .shared import SharedEntity


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the to-do list, if no other entry owns it."""
    hass.data[DOMAIN][SHARED_ENTITIES][TODO_PLATFORM].async_add_entry(
        config_entry, async_add_entities
    )


class ChoreTodoList(SharedEntity, TodoListEntity):
    """The to-do list with the chores that are due today or overdue."""

    _attr_name = SHARED_NAME
    _attr_unique_id = f"{DOMAIN}_todo"
    _attr_translation_key = "chores"
    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM

    @callback
    def _async_update_from_chores(self) -> None:
        """List the due chores, the oldest due date first."""
        today = helpers.now().date()
        self._attr_todo_items = sorted(
            (
                TodoItem(
                    uid=chore.unique_id,
                    summary=chore.name,
                    status=TodoItemStatus.NEEDS_ACTION,
                    due=chore.next_due_date,
                    description=chore.notes,
                )
                for chore in self._chores
                if chore.next_due_date is not None and chore.next_due_date <= today
            ),
            key=lambda item: (item.due, item.summary),
        )

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Complete the chore of an item."""
        if item.status is not None and item.status != TodoItemStatus.COMPLETED:
            raise ServiceValidationError(
                "A chore in this list can only be completed. "
                "Change its other settings in the settings of the chore"
            )
        for chore in self._chores:
            if chore.unique_id == item.uid:
                await chore.complete(helpers.now())
