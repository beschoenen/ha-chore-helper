"""An entity for a single chore."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from collections.abc import Generator, Iterable
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    ATTR_HIDDEN,
    CONF_NAME,
)
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.restore_state import RestoreEntity

from . import const, helpers
from .const import LOGGER


def _split(dates: str | None) -> list[str]:
    """Split a state attribute into its dates."""
    return dates.split() if dates else []


def _join(dates: Iterable[str]) -> str | None:
    """Join dates to a state attribute, None if there are no dates."""
    return " ".join(sorted(dates)) or None


class Chore(RestoreEntity):
    """Chore Sensor class."""

    __slots__ = (
        "_attr_icon",
        "_attr_name",
        "_attr_state",
        "_due_dates",
        "_date_format",
        "_days",
        "_first_month",
        "_hidden",
        "_icon_normal",
        "_icon_today",
        "_icon_tomorrow",
        "_icon_overdue",
        "_last_month",
        "_last_polled",
        "_last_updated",
        "_manual",
        "_next_due_date",
        "_forecast_dates",
        "_overdue",
        "_overdue_days",
        "_frequency",
        "_start_date",
        "_offset_dates",
        "_add_dates",
        "_remove_dates",
        "notes",
        "show_overdue_today",
        "config_entry",
        "last_completed",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read configuration and initialise class variables."""
        config = config_entry.options
        self.config_entry = config_entry
        self._attr_name = (
            config_entry.title
            if config_entry.title is not None
            else config.get(CONF_NAME)
        )
        self._hidden = config.get(ATTR_HIDDEN, False)
        self.notes: str | None = config.get(const.CONF_NOTES)
        self._manual = config.get(const.CONF_MANUAL)
        first_month = config.get(const.CONF_FIRST_MONTH, const.DEFAULT_FIRST_MONTH)
        months = [m["value"] for m in const.MONTH_OPTIONS]
        self._first_month: int = (
            months.index(first_month) + 1 if first_month in months else 1
        )
        last_month = config.get(const.CONF_LAST_MONTH, const.DEFAULT_LAST_MONTH)
        self._last_month: int = (
            months.index(last_month) + 1 if last_month in months else 12
        )
        self._icon_normal = config.get(const.CONF_ICON_NORMAL)
        self._icon_today = config.get(const.CONF_ICON_TODAY)
        self._icon_tomorrow = config.get(const.CONF_ICON_TOMORROW)
        self._icon_overdue = config.get(const.CONF_ICON_OVERDUE)
        self._date_format = config.get(
            const.CONF_DATE_FORMAT, const.DEFAULT_DATE_FORMAT
        )
        self._forecast_dates: int = config.get(const.CONF_FORECAST_DATES) or 0
        self.show_overdue_today: bool = (
            config.get(const.CONF_SHOW_OVERDUE_TODAY) or False
        )
        self._due_dates: list[date] = []
        self._next_due_date: date | None = None
        self._last_polled: date | None = None
        self._last_updated: datetime | None = None
        self.last_completed: datetime | None = None
        self._days: int | None = None
        self._overdue: bool = False
        self._overdue_days: int | None = None
        self._frequency: str = config.get(const.CONF_FREQUENCY)
        self._attr_state = self._days
        self._attr_icon = self._icon_normal
        self._start_date: date | None
        self._offset_dates: str = None
        self._add_dates: str = None
        self._remove_dates: str = None
        try:
            self._start_date = helpers.to_date(config.get(const.CONF_START_DATE))
        except ValueError:
            self._start_date = None

    async def async_added_to_hass(self) -> None:
        """Restore the state when the sensor is added to HA."""
        await super().async_added_to_hass()
        self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM][self.entity_id] = self

        # Restore stored state
        if (state := await self.async_get_last_state()) is not None:
            self._attr_state = state.state
            next_due_date = (
                helpers.parse_datetime(state.attributes[const.ATTR_NEXT_DATE])
                if const.ATTR_NEXT_DATE in state.attributes
                else None
            )
            self._next_due_date = (
                None if next_due_date is None else next_due_date.date()
            )
            self.last_completed = (
                helpers.parse_datetime(state.attributes[const.ATTR_LAST_COMPLETED])
                if const.ATTR_LAST_COMPLETED in state.attributes
                else None
            )
            self._overdue = state.attributes.get(const.ATTR_OVERDUE, False)
            self._overdue_days = state.attributes.get(const.ATTR_OVERDUE_DAYS, None)
            self._offset_dates = state.attributes.get(const.ATTR_OFFSET_DATES) or None
            self._add_dates = state.attributes.get(const.ATTR_ADD_DATES) or None
            self._remove_dates = state.attributes.get(const.ATTR_REMOVE_DATES) or None

        # The first update needs the restored state, so it cannot run earlier.
        await self.async_update()
        self._async_notify_shared_entities()

    async def async_will_remove_from_hass(self) -> None:
        """Remove the chore when the sensor is removed from HA."""
        await super().async_will_remove_from_hass()
        del self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM][self.entity_id]
        self._async_notify_shared_entities()

    @callback
    def _async_notify_shared_entities(self) -> None:
        """Let the calendar and the to-do list show the change."""
        async_dispatcher_send(self.hass, const.SIGNAL_CHORES_UPDATED)

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this sensor."""
        if "unique_id" in self.config_entry.data:  # From legacy config
            return self.config_entry.data["unique_id"]
        return self.config_entry.entry_id

    @property
    def name(self) -> str | None:
        """Return the name of the sensor."""
        return self._attr_name

    @property
    def next_due_date(self) -> date | None:
        """Return next date attribute."""
        return self._next_due_date

    @property
    def overdue(self) -> bool:
        """Return overdue attribute."""
        return self._overdue

    @property
    def overdue_days(self) -> int | None:
        """Return overdue_days attribute."""
        return self._overdue_days

    @property
    def offset_dates(self) -> str:
        """Return offset_dates attribute."""
        return self._offset_dates

    @property
    def add_dates(self) -> str:
        """Return add_dates attribute."""
        return self._add_dates

    @property
    def remove_dates(self) -> str:
        """Return remove_dates attribute."""
        return self._remove_dates

    @property
    def hidden(self) -> bool:
        """Return the hidden attribute."""
        return self._hidden

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return unit of measurement - None for numerical value."""
        return "day" if self._days == 1 else "days"

    @property
    def native_value(self) -> object:
        """Return the state of the sensor."""
        return self._attr_state

    @property
    def last_updated(self) -> datetime | None:
        """Return when the sensor was last updated."""
        return self._last_updated

    @property
    def icon(self) -> str:
        """Return the entity icon."""
        return self._attr_icon

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state attributes."""
        attributes = {
            const.ATTR_LAST_COMPLETED: self.last_completed,
            const.ATTR_LAST_UPDATED: self.last_updated,
            const.ATTR_OVERDUE: self.overdue,
            const.ATTR_OVERDUE_DAYS: self.overdue_days,
            const.ATTR_NEXT_DATE: self.next_due_date,
            const.ATTR_OFFSET_DATES: self.offset_dates,
            const.ATTR_ADD_DATES: self.add_dates,
            const.ATTR_REMOVE_DATES: self.remove_dates,
            ATTR_UNIT_OF_MEASUREMENT: self.native_unit_of_measurement,
        }
        if self.notes:
            attributes[const.ATTR_NOTES] = self.notes
        return attributes

    def __repr__(self) -> str:
        """Return main sensor parameters."""
        return (
            f"{self.__class__.__name__}(name={self._attr_name}, "
            f"entity_id={self.entity_id}, "
            f"state={self.state}, "
            f"attributes={self.extra_state_attributes})"
        )

    def _find_candidate_date(self, day1: date) -> date | None:
        """Find the next possible date starting from day1.

        Only based on calendar, not looking at include/exclude days.
        Must be implemented for each child class.
        """
        raise NotImplementedError

    async def _async_ready_for_update(self) -> bool:
        """Check if the entity is ready for the daily update."""
        return self._last_polled != helpers.now().date()

    def date_inside(self, dat: date) -> bool:
        """Check if the date is inside first and last date."""
        month = dat.month
        if self._first_month <= self._last_month:
            return bool(self._first_month <= month <= self._last_month)
        return bool(self._first_month <= month or month <= self._last_month)

    def move_to_range(self, day: date) -> date:
        """If the date is not in range, move to the range."""
        if not self.date_inside(day):
            year = day.year
            month = day.month
            months = [m["label"] for m in const.MONTH_OPTIONS]
            if self._first_month <= self._last_month < month:
                LOGGER.debug(
                    "(%s) %s outside the range, looking from %s next year",
                    self._attr_name,
                    day,
                    months[self._first_month - 1],
                )
                return date(year + 1, self._first_month, 1)
            LOGGER.debug(
                "(%s) %s outside the range, searching from %s",
                self._attr_name,
                day,
                months[self._first_month - 1],
            )
            return date(year, self._first_month, 1)
        return day

    def chore_schedule(self) -> Generator[date]:
        """Get dates within configured date range."""
        removed = set(_split(self._remove_dates))
        yield from self._scheduled_dates(removed)
        for add_date in _split(self._add_dates):
            if add_date not in removed:
                yield date.fromisoformat(add_date)

    def _scheduled_dates(self, removed: set[str]) -> Generator[date]:
        """Get the dates of the schedule, with the offsets applied."""
        offsets = self._offsets()
        last_completed = self.last_completed.date() if self.last_completed else None
        start_date: date = self._calculate_start_date()
        remaining = int(self._forecast_dates) + 1
        # A removed date or a move to the first month also takes an attempt.
        # The limit ends the search if no date is ever inside the range.
        for _ in range(2 * remaining + len(removed) + 10):
            try:
                next_due_date = self._find_candidate_date(start_date)
            except (TypeError, ValueError) as error:
                LOGGER.warning("(%s) Cannot find a due date: %s", self.name, error)
                return
            if next_due_date is None:
                return
            if (new_date := self.move_to_range(next_due_date)) != next_due_date:
                start_date = new_date
                continue
            start_date = next_due_date + timedelta(days=1)
            if next_due_date.isoformat() in removed:
                continue
            due_date = next_due_date + timedelta(
                days=offsets.get(next_due_date.isoformat(), 0)
            )
            if last_completed is not None and due_date <= last_completed:
                continue
            yield due_date
            remaining -= 1
            if remaining == 0:
                return

    def _offsets(self) -> dict[str, int]:
        """Get the offset in days for each scheduled date that is moved."""
        return {
            scheduled: int(offset)
            for scheduled, offset in (
                item.split(":") for item in _split(self._offset_dates)
            )
        }

    def _scheduled_date(self, due_date: date) -> date:
        """Get the date in the schedule that is moved to this due date."""
        offsets = self._offsets()
        if due_date.isoformat() not in offsets:
            for scheduled, offset in offsets.items():
                if date.fromisoformat(scheduled) + timedelta(days=offset) == due_date:
                    return date.fromisoformat(scheduled)
        return due_date

    async def _async_load_due_dates(self) -> None:
        """Fill the chore dates list."""
        self._due_dates = sorted(set(self.chore_schedule()))

    async def async_refresh(self) -> None:
        """Calculate the due dates again and write the state."""
        await self._async_load_due_dates()
        self.update_state()
        self.async_write_ha_state()
        self._async_notify_shared_entities()

    async def complete(self, last_completed: datetime) -> None:
        """Mark the chore as completed."""
        self.last_completed = last_completed
        # An added date stays due until a completion on or after that date. A date
        # that is added later on the day of the completion is a new due date.
        completed = last_completed.date().isoformat()
        self._add_dates = _join(d for d in _split(self._add_dates) if d > completed)
        await self.async_refresh()

    async def add_date(self, chore_date: date) -> None:
        """Add date to due dates."""
        add_dates = _split(self._add_dates)
        date_str = chore_date.isoformat()
        if date_str not in add_dates:
            self._add_dates = _join([*add_dates, date_str])
        else:
            LOGGER.warning(
                "%s was already added to %s",
                chore_date,
                self.name,
            )
        await self.async_refresh()

    async def remove_date(self, chore_date: date | None = None) -> None:
        """Remove date from chore dates."""
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            LOGGER.warning("No date to remove from %s", self.name)
            return
        chore_date = self._scheduled_date(chore_date)
        remove_dates = _split(self._remove_dates)
        date_str = chore_date.isoformat()
        if date_str not in remove_dates:
            self._remove_dates = _join([*remove_dates, date_str])
        else:
            LOGGER.warning(
                "%s was already removed from %s",
                chore_date,
                self.name,
            )
        self._add_dates = _join(d for d in _split(self._add_dates) if d != date_str)
        await self.async_refresh()

    async def offset_date(self, offset: int, chore_date: date | None = None) -> None:
        """Offset date in chore dates.

        Without a date, the offset moves the next due date from where it is now.
        """
        relative = chore_date is None
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            LOGGER.warning("No date to offset from %s", self.name)
            return
        date_str = chore_date.isoformat()
        add_dates = _split(self._add_dates)
        if date_str in add_dates:
            add_dates.remove(date_str)
            moved = (chore_date + timedelta(days=offset)).isoformat()
            self._add_dates = _join([*add_dates, moved])
        else:
            offsets = self._offsets()
            scheduled = self._scheduled_date(chore_date)
            if relative or scheduled != chore_date:
                offset += (chore_date - scheduled).days
            offsets[scheduled.isoformat()] = offset
            self._offset_dates = _join(f"{d}:{days}" for d, days in offsets.items())
        await self.async_refresh()

    def get_next_due_date(self, start_date: date) -> date | None:
        """Get the first due date on or after the start date."""
        return next((d for d in self._due_dates if d >= start_date), None)

    async def async_update(self) -> None:
        """Get the latest data and updates the states."""
        if not await self._async_ready_for_update() or not self.hass.is_running:
            return

        LOGGER.debug("(%s) Calling update", self._attr_name)
        self._last_polled = helpers.now().date()
        await self._async_load_due_dates()
        LOGGER.debug(
            "(%s) Dates loaded, firing a chore_helper_loaded event",
            self._attr_name,
        )
        event_data = {
            "entity_id": self.entity_id,
            "due_dates": helpers.dates_to_texts(self._due_dates),
        }
        self.hass.bus.async_fire("chore_helper_loaded", event_data)
        if self._manual:
            # Keep the due date that the update_state service selected.
            self._update_days()
        else:
            self.update_state()
        self._async_notify_shared_entities()

    def update_state(self) -> None:
        """Pick the first event from chore dates, update attributes."""
        LOGGER.debug("(%s) Looking for next chore date", self._attr_name)
        self._next_due_date = self._due_dates[0] if self._due_dates else None
        self._update_days()

        start_date = self._calculate_start_date().isoformat()
        self._remove_dates = _join(
            d for d in _split(self._remove_dates) if d >= start_date
        )
        self._offset_dates = _join(
            d for d in _split(self._offset_dates) if d.split(":")[0] >= start_date
        )

    def _update_days(self) -> None:
        """Count the days to the next due date and update the attributes."""
        self._last_updated = helpers.now()
        today = self._last_updated.date()
        if self._next_due_date is not None:
            LOGGER.debug(
                "(%s) next_due_date (%s), today (%s)",
                self._attr_name,
                self._next_due_date,
                today,
            )
            self._days = (self._next_due_date - today).days
            LOGGER.debug(
                "(%s) Found next chore date: %s, that is in %d days",
                self._attr_name,
                self._next_due_date,
                self._days,
            )
            self._attr_state = self._days
            if self._days > 1:
                self._attr_icon = self._icon_normal
            elif self._days < 0:
                self._attr_icon = self._icon_overdue
            elif self._days == 0:
                self._attr_icon = self._icon_today
            elif self._days == 1:
                self._attr_icon = self._icon_tomorrow
            self._overdue = self._days < 0
            self._overdue_days = 0 if self._days > -1 else abs(self._days)
        else:
            self._days = None
            self._attr_state = None
            self._attr_icon = self._icon_normal
            self._overdue = False
            self._overdue_days = None

    def calculate_day1(self, day1: date, schedule_start_date: date) -> date:
        """Calculate day1."""
        start_date = self._calculate_start_date()
        if start_date > day1:
            day1 = start_date
        if schedule_start_date > day1:
            day1 = schedule_start_date
        return day1

    def _calculate_start_date(self) -> date:
        """Calculate the first day that can have a due date.

        A completion covers its own day, so the next due date is after that day.
        """
        start_date = self._configured_start_date()
        if self.last_completed is not None:
            start_date = max(start_date, self.last_completed.date() + timedelta(days=1))
        return self.move_to_range(start_date)

    @property
    def _is_after(self) -> bool:
        """Check if the period starts at the last completion."""
        return self._frequency.startswith("after-")

    def _configured_start_date(self) -> date:
        """Get the start date from the options."""
        if self._start_date is not None:
            return self._start_date
        return date(helpers.now().year - 1, 1, 1)

    def _calculate_schedule_start_date(self) -> date:
        """Calculate start date for scheduling offsets."""
        start_date = self._configured_start_date()
        if self._is_after and self.last_completed is not None:
            start_date = max(
                start_date, self._add_period_offset(self.last_completed.date())
            )
        return start_date

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + timedelta(days=1)
