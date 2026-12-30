"""Chore Helper calendar."""

from __future__ import annotations

import contextlib
from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import Throttle

from . import helpers
from .chore import Chore
from .const import (
    CALENDAR_ADDERS,
    CALENDAR_NAME,
    CALENDAR_OWNER,
    CALENDAR_PLATFORM,
    DOMAIN,
    SENSOR_PLATFORM,
)

MIN_TIME_BETWEEN_UPDATES = timedelta(minutes=1)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the single shared chore calendar, if no other entry owns it.

    Every chore is its own config entry, but they all share one calendar. Each
    entry stores its callback, so that it can take over the calendar later.
    """
    hass.data[DOMAIN].setdefault(CALENDAR_ADDERS, {})[config_entry.entry_id] = (
        async_add_entities
    )
    _async_add_calendar(hass)


@callback
def _async_add_calendar(hass: HomeAssistant) -> None:
    """Create the calendar for the first loaded entry, if there is none."""
    domain_data = hass.data[DOMAIN]
    adders = domain_data[CALENDAR_ADDERS]
    if CALENDAR_OWNER in domain_data or not adders:
        return
    entry_id, async_add_entities = next(iter(adders.items()))
    domain_data[CALENDAR_OWNER] = entry_id
    async_add_entities([ChoreCalendar()], True)


@callback
def async_move_calendar(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """Let another entry own the calendar after an entry is unloaded."""
    hass.data[DOMAIN][CALENDAR_ADDERS].pop(config_entry.entry_id, None)
    _async_add_calendar(hass)


class ChoreCalendar(CalendarEntity):
    """The chore helper calendar class."""

    def __init__(self) -> None:
        """Create empty calendar."""
        self._cal_data: dict = {}
        self._attr_name = CALENDAR_NAME

    async def async_will_remove_from_hass(self) -> None:
        """Release ownership so another entry can create the calendar again."""
        await super().async_will_remove_from_hass()
        self.hass.data[DOMAIN].pop(CALENDAR_OWNER, None)

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        return self.hass.data[DOMAIN][CALENDAR_PLATFORM].event

    @property
    def name(self) -> str | None:
        """Return the name of the entity."""
        return self._attr_name

    async def async_update(self) -> None:
        """Update all calendars."""
        await self.hass.data[DOMAIN][CALENDAR_PLATFORM].async_update()

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Get all events in a specific time frame."""
        return await self.hass.data[DOMAIN][CALENDAR_PLATFORM].async_get_events(
            hass, start_date, end_date
        )

    @property
    def extra_state_attributes(self) -> dict | None:
        """Return the device state attributes."""
        if self.hass.data[DOMAIN][CALENDAR_PLATFORM].event is None:
            # No tasks, we don't need to show anything.
            return None
        return {}


class EntitiesCalendarData:
    """Class used by the Entities Calendar class to hold all entity events."""

    __slots__ = "_hass", "event", "entities", "_throttle"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize an Entities Calendar Data."""
        self._hass = hass
        self.event: CalendarEvent | None = None
        self.entities: list[str] = []

    def add_entity(self, entity_id: str) -> None:
        """Append entity ID to the calendar."""
        if entity_id not in self.entities:
            self.entities.append(entity_id)

    def remove_entity(self, entity_id: str) -> None:
        """Remove entity ID from the calendar."""
        with contextlib.suppress(ValueError):
            self.entities.remove(entity_id)

    async def async_get_events(
        self, hass: HomeAssistant, start_datetime: datetime, end_datetime: datetime
    ) -> list[CalendarEvent]:
        """Get all tasks in a specific time frame."""
        start_date = start_datetime.date()
        end_date = end_datetime.date()
        today = helpers.now().date()
        events: list[CalendarEvent] = []
        for chore in self._chores():
            due_date = chore.get_next_due_date(start_date)
            if _is_overdue_today(chore, today):
                # Show the overdue dates as one event, on the current day.
                if start_date <= today <= end_date:
                    events.append(_event(chore, today))
                due_date = chore.get_next_due_date(
                    max(start_date, today + timedelta(days=1))
                )
            while due_date is not None and due_date <= end_date:
                events.append(_event(chore, due_date))
                due_date = chore.get_next_due_date(due_date + timedelta(days=1))
        return events

    @Throttle(MIN_TIME_BETWEEN_UPDATES)
    async def async_update(self) -> None:
        """Find the current or next event. Overdue dates are in the past."""
        today = helpers.now().date()
        events = [
            _event(chore, due_date)
            for chore in self._chores()
            if (
                due_date := today
                if _is_overdue_today(chore, today)
                else chore.get_next_due_date(today)
            )
            is not None
        ]
        self.event = min(events, key=lambda event: event.start, default=None)

    def _chores(self) -> list[Chore]:
        """Get the loaded chores that are on the calendar."""
        chores = self._hass.data[DOMAIN][SENSOR_PLATFORM]
        return [chores[entity] for entity in self.entities if entity in chores]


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
