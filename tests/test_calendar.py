"""Tests for the single shared chore calendar."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import homeassistant.util.dt as dt_util
import pytest
from homeassistant.const import ATTR_HIDDEN
from homeassistant.core import HomeAssistant

from custom_components.chore_helper import const

from .test_reload import _setup_chore


@pytest.fixture(autouse=True)
def fixed_time(freezer: FrozenDateTimeFactory) -> None:
    """Keep the forecast of the test chore, which starts on 2026-08-01, in view."""
    freezer.move_to("2026-08-22 13:00:00+00:00")


def _calendar_entity_ids(hass: HomeAssistant) -> list[str]:
    """Return the calendar entities currently in the state machine."""
    return [
        entity_id
        for entity_id in hass.states.async_entity_ids(const.CALENDAR_PLATFORM)
        if entity_id.startswith("calendar.")
    ]


async def test_single_calendar_for_multiple_chores(hass: HomeAssistant) -> None:
    """Every chore is its own entry, but they share exactly one calendar."""
    _, first = await _setup_chore(hass, title="First chore")
    _, second = await _setup_chore(hass, title="Second chore")

    assert len(_calendar_entity_ids(hass)) == 1

    calendar_data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]
    assert sorted(calendar_data.entities) == sorted([first, second])


async def test_calendar_is_claimed_by_first_entry(hass: HomeAssistant) -> None:
    """The first entry to set up owns the calendar entity."""
    first_entry, _ = await _setup_chore(hass, title="First chore")
    await _setup_chore(hass, title="Second chore")

    assert hass.data[const.DOMAIN][const.CALENDAR_OWNER] == first_entry.entry_id


async def test_calendar_survives_reload_of_owner(hass: HomeAssistant) -> None:
    """Reloading the owning entry must leave exactly one calendar behind."""
    entry, _ = await _setup_chore(hass, title="First chore")
    await _setup_chore(hass, title="Second chore")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert len(_calendar_entity_ids(hass)) == 1
    assert hass.data[const.DOMAIN][const.CALENDAR_OWNER] == entry.entry_id


async def test_calendar_reports_chore_events(hass: HomeAssistant) -> None:
    """The shared calendar must return events for the chores on it."""
    await _setup_chore(hass, title="First chore")
    calendar_data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]

    start = dt_util.now()
    events = await calendar_data.async_get_events(
        hass, start, start + timedelta(days=60)
    )

    assert events
    assert any(event.summary == "First chore" for event in events)


async def test_calendar_next_event_is_populated(hass: HomeAssistant) -> None:
    """The calendar's next event must be derived from the chore due dates."""
    await _setup_chore(hass, title="First chore")
    calendar_data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]

    await calendar_data.async_update()

    assert calendar_data.event is not None
    assert calendar_data.event.summary == "First chore"


async def test_hidden_chore_is_not_on_the_calendar(hass: HomeAssistant) -> None:
    """A hidden chore still loads, but is kept off the calendar."""
    _, hidden = await _setup_chore(hass, title="Hidden chore", **{ATTR_HIDDEN: True})

    assert hass.states.get(hidden) is not None
    calendar_data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]
    assert hidden not in calendar_data.entities
