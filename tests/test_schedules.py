"""Tests for the dates that each frequency calculates."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta
from itertools import islice
from typing import Any
from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import homeassistant.util.dt as dt_util
import pytest
import voluptuous as vol

from custom_components.chore_helper import const, helpers
from custom_components.chore_helper.chore import Chore
from custom_components.chore_helper.chore_monthly import MonthlyChore
from custom_components.chore_helper.chore_weekly import WeeklyChore
from custom_components.chore_helper.chore_yearly import YearlyChore

from .test_reload import _setup_chore

CLASSES = {"weeks": WeeklyChore, "months": MonthlyChore, "years": YearlyChore}


def _due_dates(
    frequency: str,
    count: int = 4,
    completed: str | None = None,
    start_date: str = "2026-01-01",
    **options: Any,
) -> list[str]:
    """Return the first due dates of a chore."""
    entry = MagicMock(
        title="Test chore",
        options={
            const.CONF_FREQUENCY: frequency,
            const.CONF_START_DATE: start_date,
            const.CONF_FORECAST_DATES: 20.0,
            **options,
        },
    )
    chore: Chore = CLASSES[frequency.rsplit("-", 1)[1]](entry)
    if completed is not None:
        chore.last_completed = datetime.fromisoformat(completed).replace(
            hour=12, tzinfo=dt_util.UTC
        )
    return [day.isoformat() for day in islice(chore.chore_schedule(), count)]


def test_weekly_interval_over_new_year() -> None:
    """ISO week numbers start again in January, the interval must not."""
    assert _due_dates(
        "every-n-weeks", start_date="2026-12-07", chore_day="mon", period=3.0
    ) == ["2026-12-07", "2026-12-28", "2027-01-18", "2027-02-08"]


@pytest.mark.parametrize("period", [1, 2, 3, 4, 6])
def test_after_weeks_uses_the_first_chore_day(period: int) -> None:
    """The next date is the first chore day after the period."""
    for offset in range(400):
        completed = date(2026, 1, 2) + timedelta(days=offset)
        expected = completed + timedelta(weeks=period)
        while expected.weekday() != 5:
            expected += timedelta(days=1)
        assert _due_dates(
            "after-n-weeks",
            2,
            completed.isoformat(),
            chore_day="sat",
            period=float(period),
        ) == [
            expected.isoformat(),
            (expected + timedelta(weeks=period)).isoformat(),
        ]


@pytest.mark.parametrize("period", [1, 2, 3, 4, 5, 6, 12, 13, 24])
def test_every_months_repeats(period: int) -> None:
    """The interval must be correct for each period, also over the years."""
    months = [index * period for index in range(5)]
    assert _due_dates("every-n-months", 5, day_of_month=1.0, period=float(period)) == [
        date(2026 + month // 12, month % 12 + 1, 1).isoformat() for month in months
    ]


@pytest.mark.parametrize(
    ("period", "expected"),
    [(1, "2026-04-01"), (3, "2026-06-01"), (6, "2026-09-01"), (12, "2027-03-01")],
)
def test_after_months_uses_the_first_day_of_month(period: int, expected: str) -> None:
    """The next date is the first possible day after the period."""
    dates = _due_dates(
        "after-n-months", 1, "2026-02-10", day_of_month=1.0, period=float(period)
    )
    assert dates == [expected]


def test_after_twelve_months_without_a_day() -> None:
    """The same month of the next year is not the month of the completion."""
    dates = _due_dates("after-n-months", 2, "2026-02-10", period=12.0)
    assert dates == ["2027-02-10", "2028-02-10"]


def test_monthly_uses_the_last_day_of_a_short_month() -> None:
    """Day 31 must not stop the schedule in February."""
    assert _due_dates("every-n-months", day_of_month=31.0) == [
        "2026-01-31",
        "2026-02-28",
        "2026-03-31",
        "2026-04-30",
    ]


@pytest.mark.parametrize(
    ("offset", "completed", "expected"),
    [
        (2.0, None, ["2026-01-12", "2026-02-12"]),
        (-3.0, None, ["2026-01-07", "2026-02-07"]),
        (-3.0, "2026-02-07", ["2026-03-07", "2026-04-07"]),
    ],
)
def test_monthly_due_date_offset(
    offset: float, completed: str | None, expected: list[str]
) -> None:
    """The offset moves each due date once."""
    dates = _due_dates(
        "every-n-months", 2, completed, day_of_month=10.0, due_date_offset=offset
    )
    assert dates == expected


@pytest.mark.parametrize(
    ("day", "offset", "completed", "expected"),
    [
        (1.0, -3.0, "2026-02-05", "2026-02-26"),
        (30.0, 3.0, "2026-02-02", "2026-03-03"),
    ],
)
def test_monthly_offset_to_another_month(
    day: float, offset: float, completed: str, expected: str
) -> None:
    """A completion must not cover the due date of the next month."""
    dates = _due_dates(
        "every-n-months", 1, completed, day_of_month=day, due_date_offset=offset
    )
    assert dates == [expected]


@pytest.mark.parametrize("number", [1, 2, 3, 4, -1, -2, -3, -4])
def test_nth_weekday_of_the_month(number: int) -> None:
    """Compare with a list of the weekdays in the month."""
    for month in (date(y, m, 1) for y in range(2024, 2036) for m in range(1, 13)):
        days = [
            month.replace(day=day)
            for day in range(1, monthrange(month.year, month.month)[1] + 1)
        ]
        for weekday in range(7):
            matches = [day for day in days if day.weekday() == weekday]
            assert (
                MonthlyChore.nth_weekday_date(number, month, weekday)
                == matches[number if number < 0 else number - 1]
            )


def test_last_week_of_the_month_over_new_year() -> None:
    """The number of weeks must be correct if the ISO year changes."""
    assert MonthlyChore.nth_week_date(-1, date(2027, 1, 1), 0) == date(2027, 1, 25)
    assert MonthlyChore.nth_week_date(-1, date(2024, 12, 1), 0) == date(2024, 12, 30)


def test_yearly_on_february_29() -> None:
    """Use February 28 in a year without February 29."""
    expected = ["2028-02-29", "2029-02-28", "2030-02-28", "2031-02-28", "2032-02-29"]
    assert _due_dates("every-n-years", 5, start_date="2028-02-29") == expected
    assert (
        _due_dates("every-n-years", 5, start_date="2028-01-01", date="02/29")
        == expected
    )


@pytest.mark.parametrize(
    ("frequency", "completed", "expected"),
    [
        ("every-n-years", None, ["2026-03-15", "2028-03-15"]),
        ("after-n-years", "2026-05-01", ["2029-03-15", "2031-03-15"]),
    ],
)
def test_yearly_period(
    frequency: str, completed: str | None, expected: list[str]
) -> None:
    """The date is used for each period of two years."""
    assert _due_dates(frequency, 2, completed, date="03/15", period=2.0) == expected


def test_yearly_ignores_the_months_of_an_earlier_frequency() -> None:
    """The form of a yearly chore does not show the first and last month."""
    dates = _due_dates(
        "every-n-years", 1, date="12/01", first_month="apr", last_month="oct"
    )
    assert dates == ["2026-12-01"]


def test_month_day_text() -> None:
    """Validate the date of a yearly chore."""
    assert helpers.month_day_text("2/29") == "02/29"
    with pytest.raises(vol.Invalid):
        helpers.month_day_text("02/30")


async def test_monthly_from_the_form_without_an_order(hass: HomeAssistant) -> None:
    """The order "None" must not stop the setup of the sensor."""
    flow = hass.config_entries.flow
    result = await flow.async_init(const.DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(
        result["flow_id"],
        {
            "name": "Monthly",
            "frequency": "every-n-months",
            "display": {},
            "advanced": {},
        },
    )
    result = await flow.async_configure(
        result["flow_id"],
        {
            "period": 1,
            "day_of_month": 5,
            "weekday_order_number": "0",
            "start_date": "2026-01-01",
            "month_options": {},
            "season": {},
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.monthly") is not None


async def test_weekly_form_accepts_an_older_entry(hass: HomeAssistant) -> None:
    """An entry with the removed first week can still be edited."""
    entry, _ = await _setup_chore(hass, frequency="every-n-weeks", first_week=1.0)
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(
        result["flow_id"],
        {"frequency": "every-n-weeks", "display": {}, "advanced": {}},
    )
    assert "first_week" not in result["data_schema"].schema
    result = await options.async_configure(
        result["flow_id"], {"period": 2, "start_date": "2026-01-01", "season": {}}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
