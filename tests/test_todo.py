"""Tests for the to-do list and the entities that all chores share."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import homeassistant.util.dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.chore_helper import const

from .test_reload import _setup_chore

TODO = "todo.chores"
CALENDAR = "calendar.chores"


@pytest.fixture(autouse=True)
def fixed_time(freezer: FrozenDateTimeFactory) -> None:
    """Start on a known day."""
    freezer.move_to("2026-08-22 13:00:00+00:00")


async def _items(hass: HomeAssistant) -> list[dict[str, str]]:
    """Return the items that a to-do card shows."""
    result = await hass.services.async_call(
        "todo", "get_items", {"entity_id": TODO}, blocking=True, return_response=True
    )
    return result[TODO]["items"]


async def test_list_shows_due_chores(hass: HomeAssistant) -> None:
    """Show what is due today or overdue, the oldest first."""
    await _setup_chore(hass, title="Today", start_date="2026-08-22")
    await _setup_chore(
        hass, title="Overdue", start_date="2026-08-20", notes="Blue cloth"
    )
    await _setup_chore(hass, title="Tomorrow", start_date="2026-08-23")
    await _setup_chore(hass, title="No date", frequency="blank")

    assert hass.states.get(TODO).state == "2"
    items = await _items(hass)
    assert [(item["summary"], item["due"]) for item in items] == [
        ("Overdue", "2026-08-20"),
        ("Today", "2026-08-22"),
    ]
    assert items[0]["description"] == "Blue cloth"
    assert "description" not in items[1]


async def test_check_an_item_completes_the_chore(hass: HomeAssistant) -> None:
    """The list, the sensor and the calendar must change at once."""
    _, entity_id = await _setup_chore(hass, title="Dust", start_date="2026-08-22")
    _, other = await _setup_chore(hass, title="Vacuum", start_date="2026-08-22")
    assert hass.states.get(CALENDAR).state == "on"
    for item, count in (("Dust", "1"), ("Vacuum", "0")):
        await hass.services.async_call(
            "todo",
            "update_item",
            {"entity_id": TODO, "item": item, "status": "completed"},
            blocking=True,
        )
        assert hass.states.get(TODO).state == count
    for chore in (entity_id, other):
        state = hass.states.get(chore)
        assert state.state == "7"
        assert state.attributes[const.ATTR_LAST_COMPLETED] == dt_util.now()
    assert hass.states.get(CALENDAR).state == "off"
    assert hass.states.get(CALENDAR).attributes["start_time"].startswith("2026-08-29")


async def test_rename_is_an_error(hass: HomeAssistant) -> None:
    """A chore cannot be renamed in the list, and it must stay due."""
    await _setup_chore(hass, title="Dust", start_date="2026-08-22")
    with pytest.raises(ServiceValidationError, match="only be completed"):
        await hass.services.async_call(
            "todo",
            "update_item",
            {"entity_id": TODO, "item": "Dust", "rename": "Vacuum"},
            blocking=True,
        )
    assert hass.states.get(TODO).state == "1"


async def test_list_changes_at_midnight(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A chore appears on its due date without an action."""
    await _setup_chore(hass, title="Dust", start_date="2026-08-23")
    assert hass.states.get(TODO).state == "0"
    freezer.tick(timedelta(days=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(TODO).state == "1"


@pytest.mark.parametrize("entity_id", [TODO, CALENDAR])
async def test_settings_survive_removal_of_the_owner(
    hass: HomeAssistant, entity_id: str
) -> None:
    """A new owner must keep the name and the entity ID of the user."""
    first, _ = await _setup_chore(hass, title="First")
    second, _ = await _setup_chore(hass, title="Second")
    registry = er.async_get(hass)
    new_id = f"{entity_id}_at_home"
    registry.async_update_entity(entity_id, new_entity_id=new_id, name="My chores")
    await hass.async_block_till_done()

    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    entry = registry.async_get(new_id)
    assert entry.config_entry_id == second.entry_id
    assert hass.states.get(new_id).attributes["friendly_name"] == "My chores"
    assert hass.states.get(entity_id) is None

    await hass.config_entries.async_remove(second.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(new_id) is None


@pytest.mark.parametrize("entity_id", [TODO, CALENDAR])
async def test_disabled_entity_stays_disabled(
    hass: HomeAssistant, entity_id: str
) -> None:
    """A user who does not want the entity must not get it back."""
    first, _ = await _setup_chore(hass, title="First")
    second, chore = await _setup_chore(hass, title="Second")
    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id) is None

    await hass.config_entries.async_reload(second.entry_id)
    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(entity_id).disabled
    assert hass.states.get(entity_id) is None
    assert hass.states.get(chore) is not None
