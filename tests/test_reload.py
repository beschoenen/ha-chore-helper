"""Tests for reloading a chore after its options are edited."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chore_helper import const

OPTIONS = {
    const.CONF_FREQUENCY: "every-n-days",
    const.CONF_PERIOD: 7,
    const.CONF_ICON_NORMAL: const.DEFAULT_ICON_NORMAL,
    const.CONF_START_DATE: "2026-08-01",
    const.CONF_FORECAST_DATES: 5,
}


async def _setup_chore(hass: HomeAssistant) -> tuple[MockConfigEntry, str]:
    """Set up a single chore and return its config entry and entity id."""
    entry = MockConfigEntry(
        domain=const.DOMAIN,
        title="Test chore",
        options=OPTIONS,
        version=const.CONFIG_VERSION,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    entity_ids = list(hass.data[const.DOMAIN][const.SENSOR_PLATFORM])
    assert len(entity_ids) == 1
    return entry, entity_ids[0]


async def test_entry_can_be_unloaded(hass: HomeAssistant) -> None:
    """The entry must support unloading, otherwise it cannot be reloaded."""
    entry, entity_id = await _setup_chore(hass)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entity_id not in hass.data[const.DOMAIN][const.SENSOR_PLATFORM]


async def test_options_update_keeps_entity_available(hass: HomeAssistant) -> None:
    """Editing the options must reload the entry, not leave the entity broken."""
    entry, entity_id = await _setup_chore(hass)
    assert hass.states.get(entity_id) is not None

    hass.config_entries.async_update_entry(
        entry, options={**OPTIONS, const.CONF_PERIOD: 14}
    )
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state != STATE_UNAVAILABLE

    # The reloaded entity is the new one, holding the updated options.
    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
    assert chore.config_entry.options[const.CONF_PERIOD] == 14


async def test_repeated_options_updates_reload_once(hass: HomeAssistant) -> None:
    """The update listener must not accumulate across reloads."""
    entry, entity_id = await _setup_chore(hass)

    for period in (14, 21, 28):
        hass.config_entries.async_update_entry(
            entry, options={**OPTIONS, const.CONF_PERIOD: period}
        )
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED

    assert len(entry.update_listeners) == 1
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state != STATE_UNAVAILABLE
