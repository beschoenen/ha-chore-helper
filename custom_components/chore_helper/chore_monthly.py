"""Entity for a monthly chore."""

from __future__ import annotations

from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const
from .chore import Chore


class MonthlyChore(Chore):
    """Chore every nth weekday of each month."""

    __slots__ = (
        "_day_of_month",
        "_chore_day",
        "_monthly_force_week_numbers",
        "_period",
        "_order_number",
        "_due_date_offset",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Monthly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        day_of_month = config.get(const.CONF_DAY_OF_MONTH)
        self._day_of_month: int | None = (
            int(day_of_month) if day_of_month is not None and day_of_month > 0 else None
        )
        self._chore_day = config.get(const.CONF_CHORE_DAY, None)
        self._monthly_force_week_numbers = config.get(
            const.CONF_FORCE_WEEK_NUMBERS, False
        )
        self._due_date_offset = int(config.get(const.CONF_DUE_DATE_OFFSET) or 0)
        # The option "None" is stored as None, or as "0" in older entries.
        self._order_number = int(config.get(const.CONF_WEEKDAY_ORDER_NUMBER) or 1) or 1
        self._period = int(config.get(const.CONF_PERIOD) or 1)

    @staticmethod
    def nth_week_date(week_number: int, date_of_month: date, chore_day: int) -> date:
        """Find weekday in the nth week of the month."""
        first_of_month = date_of_month.replace(day=1)
        first_monday = first_of_month - timedelta(days=first_of_month.weekday())
        if week_number < 0:
            last_of_month = first_of_month + relativedelta(day=31)
            weeks = (last_of_month - first_monday).days // 7 + 1
            week_number = max(weeks + week_number + 1, 1)
        return first_monday + timedelta(days=chore_day + (week_number - 1) * 7)

    @staticmethod
    def nth_weekday_date(
        weekday_number: int, date_of_month: date, chore_day: int
    ) -> date:
        """Find nth weekday of the month."""
        if weekday_number < 0:
            last_of_month = date_of_month + relativedelta(day=31)
            last = last_of_month - timedelta(
                days=(last_of_month.weekday() - chore_day) % 7
            )
            return last + timedelta(days=(weekday_number + 1) * 7)
        first_of_month = date_of_month.replace(day=1)
        first = first_of_month + timedelta(
            days=(chore_day - first_of_month.weekday()) % 7
        )
        return first + timedelta(days=(weekday_number - 1) * 7)

    def _due_date_in(self, month: date, start_date: date) -> date:
        """Get the due date of a month, with the offset applied."""
        if self._chore_day is None:
            day = self._day_of_month or start_date.day
            due_date = month + relativedelta(day=day)  # At most the last day
        else:
            chore_day = WEEKDAYS.index(self._chore_day)
            if self._monthly_force_week_numbers:
                due_date = self.nth_week_date(self._order_number, month, chore_day)
            else:
                due_date = self.nth_weekday_date(self._order_number, month, chore_day)
        return due_date + timedelta(days=self._due_date_offset)

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(months=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        """Calculate possible date, for monthly frequency."""
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        if self.last_completed is not None:
            # A completion covers the rest of its calendar month. An offset moves
            # the limits of the month together with the due dates.
            offset = timedelta(days=self._due_date_offset)
            completed = self.last_completed.date() - offset
            day1 = max(day1, completed + relativedelta(months=1, day=1) + offset)

        month = start_date.replace(day=1)
        if self._is_after and self._due_date_in(month, start_date) < start_date:
            month += relativedelta(months=1)
        while (due_date := self._due_date_in(month, start_date)) < day1:
            month += relativedelta(months=self._period)
        return due_date
