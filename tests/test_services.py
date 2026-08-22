"""Tests for the chore_helper services updating the state immediately."""

from __future__ import annotations

from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import HomeAssistant

from custom_components.chore_helper import const

from .test_reload import _setup_chore


async def test_complete_writes_state_immediately(hass: HomeAssistant) -> None:
    """Completing a chore must show up without waiting for the next poll."""
    _, entity_id = await _setup_chore(hass)

    before = hass.states.get(entity_id)
    assert before is not None
    assert before.attributes.get(const.ATTR_LAST_COMPLETED) is None

    await hass.services.async_call(
        const.DOMAIN,
        "complete",
        {CONF_ENTITY_ID: [entity_id]},
        blocking=True,
    )

    # No time is advanced here, so nothing has polled the entity.
    after = hass.states.get(entity_id)
    assert after is not None
    assert after.attributes.get(const.ATTR_LAST_COMPLETED) is not None
    assert after.last_updated > before.last_updated


async def test_add_date_writes_state_immediately(hass: HomeAssistant) -> None:
    """Adding a due date must show up without waiting for the next poll."""
    _, entity_id = await _setup_chore(hass)

    before = hass.states.get(entity_id)
    assert before is not None

    await hass.services.async_call(
        const.DOMAIN,
        "add_date",
        {CONF_ENTITY_ID: [entity_id], const.CONF_DATE: "2026-08-25"},
        blocking=True,
    )

    after = hass.states.get(entity_id)
    assert after is not None
    assert after.attributes.get(const.ATTR_ADD_DATES) == "2026-08-25"
    assert after.last_updated > before.last_updated


async def test_update_state_writes_state_immediately(hass: HomeAssistant) -> None:
    """The update_state service must push the recalculated state right away."""
    _, entity_id = await _setup_chore(hass)

    before = hass.states.get(entity_id)
    assert before is not None

    await hass.services.async_call(
        const.DOMAIN,
        "update_state",
        {CONF_ENTITY_ID: [entity_id]},
        blocking=True,
    )

    after = hass.states.get(entity_id)
    assert after is not None
    assert after.attributes.get(const.ATTR_LAST_UPDATED) is not None
    assert after.last_updated > before.last_updated
