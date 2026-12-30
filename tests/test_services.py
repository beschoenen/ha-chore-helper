"""Tests for the chore_helper services updating the state immediately."""

from __future__ import annotations

from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar, entity_registry as er
import pytest
import voluptuous as vol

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


def _completed(hass: HomeAssistant, entity_id: str) -> bool:
    """Check if a chore was completed."""
    return hass.states.get(entity_id).attributes[const.ATTR_LAST_COMPLETED] is not None


async def test_area_target(hass: HomeAssistant) -> None:
    """The service form offers areas, so the services must accept them."""
    _, first = await _setup_chore(hass, title="First chore")
    _, second = await _setup_chore(hass, title="Second chore")
    area = ar.async_get(hass).async_create("Kitchen")
    registry = er.async_get(hass)
    registry.async_update_entity(first, area_id=area.id)
    lamp = registry.async_get_or_create("light", "test", "lamp")
    registry.async_update_entity(lamp.entity_id, area_id=area.id)

    await hass.services.async_call(
        const.DOMAIN, "complete", target={"area_id": area.id}, blocking=True
    )
    assert _completed(hass, first)
    assert not _completed(hass, second)


@pytest.mark.parametrize("as_list", [True, False])
async def test_entity_and_all_targets(hass: HomeAssistant, as_list: bool) -> None:
    """Existing calls with an entity ID in the data must continue to work."""
    _, first = await _setup_chore(hass, title="First chore")
    _, second = await _setup_chore(hass, title="Second chore")
    await hass.services.async_call(
        const.DOMAIN,
        "complete",
        {CONF_ENTITY_ID: [first] if as_list else first},
        blocking=True,
    )
    assert _completed(hass, first)
    assert not _completed(hass, second)
    await hass.services.async_call(
        const.DOMAIN, "complete", {CONF_ENTITY_ID: "all"}, blocking=True
    )
    assert _completed(hass, second)


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("complete", {}),
        ("update_state", {}),
        ("add_date", {"date": "2026-08-25"}),
        ("remove_date", {}),
        ("offset_date", {"offset": 1}),
    ],
)
async def test_unknown_chore_is_an_error(
    hass: HomeAssistant, service: str, data: dict
) -> None:
    """The caller must see the error, and no chore may change."""
    _, entity_id = await _setup_chore(hass)
    before = hass.states.get(entity_id)
    with pytest.raises(ServiceValidationError, match="sensor.missing"):
        await hass.services.async_call(
            const.DOMAIN,
            service,
            {CONF_ENTITY_ID: [entity_id, "sensor.missing"], **data},
            blocking=True,
        )
    assert hass.states.get(entity_id) == before


async def test_offset_without_a_date(hass: HomeAssistant) -> None:
    """The offset moves the next due date, also if it was moved before."""
    _, entity_id = await _setup_chore(hass, start_date="2026-08-01")
    for offset in (2, 1):
        await hass.services.async_call(
            const.DOMAIN,
            "offset_date",
            {CONF_ENTITY_ID: entity_id, "offset": offset},
            blocking=True,
        )
    attributes = hass.states.get(entity_id).attributes
    assert attributes[const.ATTR_OFFSET_DATES] == "2026-08-01:3"
    assert attributes[const.ATTR_NEXT_DATE].isoformat() == "2026-08-04"


async def test_target_is_required(hass: HomeAssistant) -> None:
    """A call without a target is not valid."""
    await _setup_chore(hass)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(const.DOMAIN, "complete", {}, blocking=True)
