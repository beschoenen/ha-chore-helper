"""Tests for the due dates and the state of a chore over several days."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import HomeAssistant
import homeassistant.util.dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.chore_helper import const

from .test_reload import _setup_chore

WEEKLY = {const.CONF_FREQUENCY: "every-n-days", const.CONF_PERIOD: 7.0}
AFTER_SATURDAY = {
    const.CONF_FREQUENCY: "after-n-weeks",
    const.CONF_PERIOD: 1.0,
    const.CONF_CHORE_DAY: "sat",
    const.CONF_START_DATE: "2026-01-01",
}
BLANK = {const.CONF_FREQUENCY: "blank"}


class Chore:
    """Drive one chore through the services and the clock."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        """Set the first day."""
        self.hass = hass
        self.freezer = freezer
        self.entity_id = ""

    async def setup(self, **options: Any) -> Chore:
        """Set up the chore."""
        _, self.entity_id = await _setup_chore(self.hass, **options)
        return self

    async def go_to(self, when: str) -> None:
        """Move the clock and let Home Assistant poll the chore."""
        time = datetime.fromisoformat(when)
        self.freezer.move_to(time.replace(tzinfo=dt_util.get_default_time_zone()))
        for _ in range(2):
            self.freezer.tick(timedelta(seconds=11))
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done(wait_background_tasks=True)

    async def call(self, service: str, **data: Any) -> None:
        """Call a service of the integration for this chore."""
        await self.hass.services.async_call(
            const.DOMAIN,
            service,
            {CONF_ENTITY_ID: self.entity_id, **data},
            blocking=True,
        )

    @property
    def state(self) -> str:
        """Return the state."""
        return self.hass.states.get(self.entity_id).state

    def attribute(self, name: str) -> Any:
        """Return an attribute."""
        return self.hass.states.get(self.entity_id).attributes[name]

    @property
    def next(self) -> str | None:
        """Return the next due date."""
        due_date = self.attribute(const.ATTR_NEXT_DATE)
        return due_date.isoformat() if isinstance(due_date, date) else due_date


@pytest.fixture
async def chore(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Chore:
    """Return a chore driver at noon on Tuesday 2026-12-01."""
    result = Chore(hass, freezer)
    await result.go_to("2026-12-01T12:00")
    return result


async def test_completed_on_the_due_day_is_not_due_the_next_day(chore: Chore) -> None:
    """A completion covers the due date of the same day."""
    await chore.setup(**WEEKLY, start_date="2026-12-01")
    await chore.go_to("2026-12-08T12:00")
    await chore.call("complete")
    assert chore.next == "2026-12-15"

    await chore.go_to("2026-12-09T12:00")
    assert chore.next == "2026-12-15"
    assert chore.state == "6"


async def test_complete_shows_the_new_date_at_once(chore: Chore) -> None:
    """The next date must not depend on the forecast before the completion."""
    await chore.setup(**AFTER_SATURDAY, forecast_dates=2.0)
    await chore.go_to("2026-12-28T22:55")
    await chore.call("complete")
    assert (chore.next, chore.state) == ("2027-01-09", "12")


async def test_dates_change_at_once(chore: Chore) -> None:
    """The date services must not wait for the next daily update."""
    await chore.setup(**WEEKLY, start_date="2026-12-10")
    assert chore.next == "2026-12-10"

    await chore.call("add_date", date="2026-12-01")
    assert (chore.next, chore.state) == ("2026-12-01", "0")

    await chore.call("remove_date", date="2026-12-01")
    assert chore.next == "2026-12-10"

    await chore.call("remove_date")
    assert chore.next == "2026-12-17"

    await chore.call("offset_date", date="2026-12-17", offset=2)
    assert chore.next == "2026-12-19"


async def test_offset_of_a_date_that_was_moved_before(chore: Chore) -> None:
    """A second offset must find the date in the schedule again."""
    await chore.setup(**WEEKLY, start_date="2026-12-10")
    await chore.call("offset_date", date="2026-12-10", offset=2)
    await chore.call("offset_date", date="2026-12-12", offset=1)
    assert chore.next == "2026-12-13"
    assert chore.attribute(const.ATTR_OFFSET_DATES) == "2026-12-10:3"

    await chore.call("remove_date")
    assert chore.next == "2026-12-17"


async def test_completed_on_an_earlier_offset_date(chore: Chore) -> None:
    """The original date of a moved chore must not come back."""
    await chore.setup(**WEEKLY, start_date="2026-12-10")
    await chore.call("offset_date", date="2026-12-10", offset=-3)
    await chore.go_to("2026-12-07T12:00")
    assert chore.state == "0"
    await chore.call("complete")
    assert chore.next == "2026-12-17"


async def test_added_date_stays_due_until_completed(chore: Chore) -> None:
    """An added date becomes overdue, and a completion clears it."""
    await chore.setup(**AFTER_SATURDAY)
    await chore.call("complete")
    await chore.go_to("2026-12-03T12:00")
    await chore.call("add_date", date="2026-12-03")
    assert chore.state == "0"

    await chore.go_to("2026-12-04T12:00")
    assert chore.state == "-1"

    await chore.call("complete")
    assert chore.attribute(const.ATTR_ADD_DATES) is None
    assert chore.next == "2026-12-12"
    await chore.go_to("2026-12-05T12:00")
    assert chore.next == "2026-12-12"


async def test_added_again_on_the_day_of_completion(chore: Chore) -> None:
    """An appliance can finish a second time after the chore was done."""
    await chore.setup(**AFTER_SATURDAY)
    await chore.call("add_date", date="2026-12-01")
    await chore.call("complete")
    assert chore.state != "0"
    await chore.call("add_date", date="2026-12-01")
    assert chore.state == "0"

    await chore.go_to("2026-12-02T12:00")
    assert chore.state == "-1"


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("add_date", {"date": "2026-12-02"}),
        ("remove_date", {"date": "2026-12-02"}),
        ("offset_date", {"date": "2026-12-02", "offset": 1}),
    ],
)
async def test_chore_works_after_the_last_date_expires(
    chore: Chore, service: str, data: dict[str, Any]
) -> None:
    """An empty list of dates must not stop the updates."""
    await chore.setup(**WEEKLY, start_date="2026-12-02")
    await chore.call(service, **data)
    await chore.go_to("2026-12-05T12:00")
    await chore.call("complete")
    await chore.go_to("2026-12-06T12:00")
    await chore.call("complete")
    assert (chore.next, chore.state) == ("2026-12-09", "3")
    for name in (
        const.ATTR_ADD_DATES,
        const.ATTR_REMOVE_DATES,
        const.ATTR_OFFSET_DATES,
    ):
        assert chore.attribute(name) is None


async def test_restore_of_expired_dates(chore: Chore) -> None:
    """Version 0.6.0 can leave an empty string in the stored state."""
    entry, chore.entity_id = await _setup_chore(chore.hass, **AFTER_SATURDAY)
    chore.hass.states.async_set(
        chore.entity_id,
        "-16",
        {
            const.ATTR_ADD_DATES: "",
            const.ATTR_REMOVE_DATES: "",
            const.ATTR_OFFSET_DATES: "",
            const.ATTR_NEXT_DATE: "2026-11-15",
            const.ATTR_LAST_COMPLETED: "2026-11-30T16:25:08+01:00",
        },
    )
    assert await chore.hass.config_entries.async_reload(entry.entry_id)
    await chore.hass.async_block_till_done()
    assert chore.next == "2026-12-12"
    assert chore.attribute(const.ATTR_ADD_DATES) is None


async def test_manual_update_counts_the_days(chore: Chore) -> None:
    """A manual chore keeps its due date, but the day count goes on."""
    await chore.setup(**WEEKLY, start_date="2026-12-02", manual_update=True)
    await chore.call("update_state")
    assert (chore.next, chore.state) == ("2026-12-02", "1")

    await chore.go_to("2026-12-04T12:00")
    assert (chore.next, chore.state) == ("2026-12-02", "-2")
    assert chore.attribute(const.ATTR_OVERDUE_DAYS) == 2


@pytest.mark.parametrize("manual_update", [False, True])
async def test_loaded_event_fires_once_a_day(chore: Chore, manual_update: bool) -> None:
    """The event must not follow the polling interval."""
    await chore.setup(**WEEKLY, start_date="2026-12-02", manual_update=manual_update)
    await chore.call("update_state")
    events = async_capture_events(chore.hass, "chore_helper_loaded")
    await chore.go_to("2026-12-01T13:00")
    assert len(events) == 0
    await chore.go_to("2026-12-02T12:00")
    await chore.go_to("2026-12-02T13:00")
    assert len(events) == 1
    assert events[0].data["due_dates"][0] == "2026-12-02"


async def test_blank_chore_uses_added_dates(chore: Chore) -> None:
    """A chore without a schedule is due on the added dates."""
    await chore.setup(**BLANK)
    assert chore.next is None

    await chore.call("add_date", date="2026-12-03")
    assert (chore.next, chore.state) == ("2026-12-03", "2")
    await chore.call("offset_date", date="2026-12-03", offset=1)
    await chore.go_to("2026-12-05T12:00")
    assert (chore.next, chore.state) == ("2026-12-04", "-1")

    await chore.call("complete")
    assert (chore.next, chore.state) == (None, "unknown")


async def test_removed_date_without_forecast(chore: Chore) -> None:
    """A removed date must not use up the forecast."""
    await chore.setup(**WEEKLY, start_date="2026-12-03", forecast_dates=0.0)
    await chore.call("remove_date", date="2026-12-03")
    assert chore.next == "2026-12-10"


async def test_season_without_forecast(chore: Chore) -> None:
    """A move to the first month must not use up the forecast."""
    await chore.setup(
        **WEEKLY,
        start_date="2026-10-28",
        first_month="apr",
        last_month="oct",
        forecast_dates=0.0,
    )
    await chore.go_to("2026-12-02T12:00")
    assert chore.next == "2026-10-28"
    await chore.call("complete", last_completed="2026-10-28 12:00:00")
    assert chore.next == "2027-04-07"
