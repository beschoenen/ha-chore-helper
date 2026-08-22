"""Tests for unloading and reloading a chore config entry."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chore_helper import const
from custom_components.chore_helper.config_flow import ChoreHelperConfigFlowHandler

OPTIONS = {
    const.CONF_FREQUENCY: "every-n-days",
    const.CONF_PERIOD: 7,
    const.CONF_ICON_NORMAL: const.DEFAULT_ICON_NORMAL,
    const.CONF_START_DATE: "2026-08-01",
    const.CONF_FORECAST_DATES: 5,
}


async def _setup_chore(
    hass: HomeAssistant, title: str = "Test chore", **options
) -> tuple[MockConfigEntry, str]:
    """Set up a single chore and return its config entry and entity id."""
    known = set(hass.data.get(const.DOMAIN, {}).get(const.SENSOR_PLATFORM, {}))
    entry = MockConfigEntry(
        domain=const.DOMAIN,
        title=title,
        options={**OPTIONS, **options},
        version=const.CONFIG_VERSION,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    added = set(hass.data[const.DOMAIN][const.SENSOR_PLATFORM]) - known
    assert len(added) == 1
    return entry, added.pop()


async def test_entry_can_be_unloaded(hass: HomeAssistant) -> None:
    """The entry must support unloading, otherwise it cannot be reloaded."""
    entry, entity_id = await _setup_chore(hass)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entity_id not in hass.data[const.DOMAIN][const.SENSOR_PLATFORM]


async def test_reload_keeps_entity_available(hass: HomeAssistant) -> None:
    """Reloading must leave the chore loaded and available."""
    entry, entity_id = await _setup_chore(hass)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state != STATE_UNAVAILABLE


async def test_options_flow_reloads_and_has_no_update_listener(
    hass: HomeAssistant,
) -> None:
    """The options flow owns the reload, so no update listener may exist.

    Home Assistant raises ValueError when an options flow that reloads is
    combined with a config entry update listener, so these two facts have to
    stay in step.
    """
    entry, _ = await _setup_chore(hass)

    assert ChoreHelperConfigFlowHandler.options_flow_reloads is True
    assert not entry.update_listeners


async def test_updated_options_applied_on_reload(hass: HomeAssistant) -> None:
    """Mirror what HA does when an options flow finishes, and check the result.

    HA calls async_update_entry followed by async_schedule_reload; this asserts
    our half of that contract without depending on the HA version that added
    the automatic reload.
    """
    entry, entity_id = await _setup_chore(hass)

    assert hass.config_entries.async_update_entry(
        entry, options={**OPTIONS, const.CONF_PERIOD: 14}
    )
    hass.config_entries.async_schedule_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state != STATE_UNAVAILABLE

    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
    assert chore.config_entry.options[const.CONF_PERIOD] == 14
