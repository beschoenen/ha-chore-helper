"""Chore Helper calendar."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import helpers
from .chore import Chore
from .const import CALENDAR_PLATFORM, DOMAIN, SHARED_ENTITIES, SHARED_NAME
from .shared import SharedEntity


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the calendar, if no other entry owns it."""
    hass.data[DOMAIN][SHARED_ENTITIES][CALENDAR_PLATFORM].async_add_entry(
        config_entry, async_add_entities
    )


class ChoreCalendar(SharedEntity, CalendarEntity):
    """The calendar with the due dates of all chores."""

    _attr_name = SHARED_NAME
    _attr_unique_id = f"{DOMAIN}_calendar"
    _attr_translation_key = "chores"
    _event: CalendarEvent | None = None

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next event."""
        return self._event

    @callback
    def _async_update_from_chores(self) -> None:
        """Find the current or next event. Overdue dates are in the past."""
        today = helpers.now().date()
        events = [
            _event(chore, due_date)
            for chore in self._visible_chores
            if (
                due_date := today
                if _is_overdue_today(chore, today)
                else chore.get_next_due_date(today)
            )
            is not None
        ]
        self._event = min(events, key=lambda event: event.start, default=None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Get all events in a specific time frame."""
        first = start_date.date()
        last = end_date.date()
        today = helpers.now().date()
        events: list[CalendarEvent] = []
        for chore in self._visible_chores:
            due_date = chore.get_next_due_date(first)
            if _is_overdue_today(chore, today):
                # Show the overdue dates as one event, on the current day.
                if first <= today <= last:
                    events.append(_event(chore, today))
                due_date = chore.get_next_due_date(
                    max(first, today + timedelta(days=1))
                )
            while due_date is not None and due_date <= last:
                events.append(_event(chore, due_date))
                due_date = chore.get_next_due_date(due_date + timedelta(days=1))
        return events

    @property
    def _visible_chores(self) -> list[Chore]:
        """Return the chores that are not hidden in the calendar."""
        return [chore for chore in self._chores if not chore.hidden]


def _is_overdue_today(chore: Chore, today: date) -> bool:
    """Check if an overdue chore must be shown on the current day."""
    return (
        chore.show_overdue_today
        and chore.next_due_date is not None
        and chore.next_due_date < today
    )


def _event(chore: Chore, due_date: date) -> CalendarEvent:
    """Create the event for a due date."""
    return CalendarEvent(
        summary=chore.name or "Unknown",
        start=due_date,
        end=due_date + timedelta(days=1),
        description=chore.notes,
    )
