"""Entity for a yearly chore."""

from __future__ import annotations

from calendar import monthrange
from datetime import date

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry

from . import const, helpers
from .chore import Chore


class YearlyChore(Chore):
    """Chore every n years or after n years."""

    __slots__ = (
        "_period",
        "_date",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Yearly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        self._period = int(config.get(const.CONF_PERIOD) or 1)
        due_date = config.get(const.CONF_DATE)
        self._date = due_date if due_date and due_date != "0" else None
        # The options of a yearly chore have no months, but they can still contain
        # the months of an earlier frequency.
        self._first_month = 1
        self._last_month = 12

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(years=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        """Calculate possible date, for yearly frequency."""
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        if self._date is not None:
            month, day = helpers.month_and_day(self._date)
        else:
            month, day = start_date.month, start_date.day

        def due_date(year: int) -> date:
            """Get the due date in a year, February 28 if there is no 29th."""
            return date(year, month, min(day, monthrange(year, month)[1]))

        year = start_date.year
        if self._is_after and due_date(year) < start_date:
            year += 1
        while due_date(year) < day1:
            year += self._period
        return due_date(year)
