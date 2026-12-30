"""Entity for a weekly chore."""

from __future__ import annotations

from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const
from .chore import Chore


class WeeklyChore(Chore):
    """Chore every n weeks or after n weeks."""

    __slots__ = "_chore_day", "_period"

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Weekly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        self._chore_day = config.get(const.CONF_CHORE_DAY)
        self._period = int(config.get(const.CONF_PERIOD) or 1)

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + timedelta(weeks=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        """Calculate possible date, for weekly frequency."""
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        if self._chore_day is not None:
            day_index = WEEKDAYS.index(self._chore_day)
        else:  # if chore day is not set, just repeat the start date's day
            day_index = start_date.weekday()

        # The chore day in the week of the start date. An "after" chore is due on
        # the first chore day after the period, also if that is in the next week.
        first_date = start_date + timedelta(days=day_index - start_date.weekday())
        if self._is_after and first_date < start_date:
            first_date += timedelta(weeks=1)

        interval = 7 * self._period
        intervals = max(0, -((first_date - day1).days // interval))
        return first_date + timedelta(days=intervals * interval)
