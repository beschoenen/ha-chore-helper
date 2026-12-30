"""Tests for the single shared chore calendar."""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
import homeassistant.util.dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import ATTR_HIDDEN, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State

from custom_components.chore_helper import const

from .test_reload import _setup_chore

CALENDAR = "calendar.chores"


@pytest.fixture(autouse=True)
def fixed_time(freezer: FrozenDateTimeFactory) -> None:
    """Keep the forecast of the test chore, which starts on 2026-08-01, in view."""
    freezer.move_to("2026-08-22 13:00:00+00:00")


def _owner(hass: HomeAssistant) -> str | None:
    """Return the config entry that owns the calendar."""
    shared = hass.data[const.DOMAIN][const.SHARED_ENTITIES]
    return shared[const.CALENDAR_PLATFORM].entry_id


async def get_events(
    hass: HomeAssistant, start: datetime, end: datetime
) -> list[dict[str, str]]:
    """Return the events that a calendar card shows."""
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": CALENDAR, "start_date_time": start, "end_date_time": end},
        blocking=True,
        return_response=True,
    )
    return result[CALENDAR]["events"]


def _calendar_entity_ids(hass: HomeAssistant) -> list[str]:
    """Return the calendar entities currently in the state machine."""
    return [
        entity_id
        for entity_id in hass.states.async_entity_ids(const.CALENDAR_PLATFORM)
        if entity_id.startswith("calendar.")
    ]


async def test_single_calendar_for_multiple_chores(hass: HomeAssistant) -> None:
    """Every chore is its own entry, but they share exactly one calendar."""
    await _setup_chore(hass, title="First chore")
    await _setup_chore(hass, title="Second chore")

    assert len(_calendar_entity_ids(hass)) == 1
    now = dt_util.now()
    events = await get_events(hass, now, now + timedelta(days=60))
    assert {event["summary"] for event in events} == {"First chore", "Second chore"}


async def test_calendar_is_claimed_by_first_entry(hass: HomeAssistant) -> None:
    """The first entry to set up owns the calendar entity."""
    first_entry, _ = await _setup_chore(hass, title="First chore")
    await _setup_chore(hass, title="Second chore")

    assert _owner(hass) == first_entry.entry_id


async def test_calendar_survives_reload_of_owner(hass: HomeAssistant) -> None:
    """Reloading the owning entry must leave exactly one calendar behind.

    The other entry owns the calendar after the reload.
    """
    entry, _ = await _setup_chore(hass, title="First chore")
    second_entry, _ = await _setup_chore(hass, title="Second chore")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert _calendar_entity_ids(hass) == [CALENDAR]
    assert _owner(hass) == second_entry.entry_id


async def test_calendar_survives_removal_of_owner(hass: HomeAssistant) -> None:
    """Another chore must take over the calendar, also more than once."""
    first, _ = await _setup_chore(hass, title="First chore")
    second, _ = await _setup_chore(hass, title="Second chore")
    third, _ = await _setup_chore(hass, title="Third chore")

    for entry in (first, second):
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert _calendar_entity_ids(hass) == [CALENDAR]
        assert hass.states.get(CALENDAR).state != STATE_UNAVAILABLE

    await hass.config_entries.async_remove(third.entry_id)
    await hass.async_block_till_done()
    assert _calendar_entity_ids(hass) == []

    await _setup_chore(hass, title="Fourth chore")
    assert _calendar_entity_ids(hass) == [CALENDAR]


async def test_calendar_survives_disabling_the_owner(hass: HomeAssistant) -> None:
    """A disabled chore must not take the calendar with it."""
    first, _ = await _setup_chore(hass, title="First chore")
    await _setup_chore(hass, title="Second chore")
    await hass.config_entries.async_set_disabled_by(
        first.entry_id, ConfigEntryDisabler.USER
    )
    await hass.async_block_till_done()
    assert hass.states.get(CALENDAR).state != STATE_UNAVAILABLE


async def _poll_calendar(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> State | None:
    """Let the calendar update and return its state."""
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    return hass.states.get(CALENDAR)


async def test_calendar_is_on_with_an_overdue_chore(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """An overdue chore must not hide the chore that is due today."""
    await _setup_chore(hass, title="Overdue", start_date="2026-08-10", period=30)
    await _setup_chore(hass, title="Today", start_date="2026-08-22", period=30)
    state = await _poll_calendar(hass, freezer)
    assert (state.state, state.attributes["message"]) == ("on", "Today")


async def test_calendar_clears_the_event(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The event of a removed chore must not stay on the calendar."""
    first, _ = await _setup_chore(hass, title="Today", start_date="2026-08-22")
    await _setup_chore(hass, title="Without dates", frequency="blank")
    state = await _poll_calendar(hass, freezer)
    assert state.attributes["message"] == "Today"
    await hass.config_entries.async_remove(first.entry_id)
    state = await _poll_calendar(hass, freezer)
    assert state.state == "off"
    assert "message" not in state.attributes


async def test_overdue_chore_is_shown_today(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The view does not have to contain the original due date."""
    await _setup_chore(
        hass,
        title="Overdue",
        start_date="2026-08-01",
        period=60,
        show_overdue_today=True,
    )
    state = await _poll_calendar(hass, freezer)
    assert state.state == "on"

    now = dt_util.now()
    for days_before in (0, 1, 30):
        events = await get_events(
            hass, now - timedelta(days=days_before), now + timedelta(days=5)
        )
        assert [event["start"] for event in events] == ["2026-08-22"]


async def test_calendar_reports_chore_events(hass: HomeAssistant) -> None:
    """The shared calendar must return events for the chores on it."""
    await _setup_chore(hass, title="First chore")
    start = dt_util.now()
    events = await get_events(hass, start, start + timedelta(days=60))

    assert events
    assert any(event["summary"] == "First chore" for event in events)


async def test_calendar_next_event_is_populated(hass: HomeAssistant) -> None:
    """The calendar's next event must be derived from the chore due dates."""
    await _setup_chore(hass, title="First chore")
    assert hass.states.get(CALENDAR).attributes["message"] == "First chore"


async def test_hidden_chore_is_not_on_the_calendar(hass: HomeAssistant) -> None:
    """A hidden chore still loads, but is kept off the calendar."""
    _, hidden = await _setup_chore(hass, title="Hidden chore", **{ATTR_HIDDEN: True})

    assert hass.states.get(hidden) is not None
    now = dt_util.now()
    assert await get_events(hass, now, now + timedelta(days=60)) == []
    assert "message" not in hass.states.get(CALENDAR).attributes
