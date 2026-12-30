"""Tests for the forms."""

from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, section
import homeassistant.util.dt as dt_util
import pytest

from custom_components.chore_helper import const

from .test_calendar import get_events
from .test_reload import _setup_chore

TRANSLATIONS = json.loads(
    (Path(const.__file__).parent / "translations" / "en.json").read_text()
)
GENERAL = {"display": {}, "advanced": {}}
START = {"start_date": "2026-01-01"}
DETAILS = {
    "days": {"period": 3, **START, "season": {}},
    "weeks": {"period": 2, "chore_day": "sat", **START, "season": {}},
    "months": {
        "period": 1,
        "chore_day": "fri",
        "weekday_order_number": "-1",
        **START,
        "month_options": {"due_date_offset": -2},
        "season": {"first_month": "apr", "last_month": "oct"},
    },
    "years": {"period": 1, "date": "12/31", **START},
}


def _fields(data_schema: Any) -> dict[str, list[str]]:
    """Return the fields per section, with an empty key for the form itself."""
    result: dict[str, list[str]] = {"": []}
    for key, value in data_schema.schema.items():
        if isinstance(value, section):
            result[key.schema] = [field.schema for field in value.schema.schema]
        else:
            result[""].append(key.schema)
    return result


def _assert_translated(flow: str, result: dict[str, Any]) -> None:
    """Check that each field in a form has a label."""
    step = TRANSLATIONS[flow]["step"][result["step_id"]]
    for name, fields in _fields(result["data_schema"]).items():
        labels = step["sections"][name]["data"] if name else step["data"]
        assert set(fields) <= set(labels)


@pytest.mark.parametrize("kind", ["every", "after"])
@pytest.mark.parametrize("unit", list(DETAILS))
async def test_create_and_edit(hass: HomeAssistant, kind: str, unit: str) -> None:
    """Create a chore with each frequency, then submit the edit form."""
    frequency = f"{kind}-n-{unit}"
    flow = hass.config_entries.flow
    result = await flow.async_init(const.DOMAIN, context={"source": SOURCE_USER})
    _assert_translated("config", result)
    result = await flow.async_configure(
        result["flow_id"],
        {
            "name": "Dust",
            "frequency": frequency,
            "notes": "Use the blue cloth",
            "display": {"icon_normal": "mdi:feather"},
            "advanced": {"forecast_dates": 4},
        },
    )
    _assert_translated("config", result)
    assert result["description_placeholders"]["frequency"]
    result = await flow.async_configure(result["flow_id"], DETAILS[unit])
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY

    details = {k: v for k, v in DETAILS[unit].items() if not isinstance(v, dict)}
    for values in DETAILS[unit].values():
        if isinstance(values, dict):
            details.update(values)
    expected = {
        "name": "Dust",
        "frequency": frequency,
        "notes": "Use the blue cloth",
        "icon_normal": "mdi:feather",
        "forecast_dates": 4,
        **details,
    }
    entry = result["result"]
    assert entry.options == expected
    state = hass.states.get("sensor.dust")
    assert state.attributes["notes"] == "Use the blue cloth"
    assert state.state != "unknown"

    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    _assert_translated("options", result)
    result = await options.async_configure(
        result["flow_id"],
        {
            "frequency": frequency,
            "display": {"icon_normal": "mdi:feather"},
            "advanced": {"forecast_dates": 4},
        },
    )
    _assert_translated("options", result)
    result = await options.async_configure(result["flow_id"], DETAILS[unit])
    await hass.async_block_till_done()
    expected.pop("notes")
    assert entry.options == expected
    assert "notes" not in hass.states.get("sensor.dust").attributes


async def test_the_form_shows_the_stored_values(hass: HomeAssistant) -> None:
    """A closed section must not lose or hide a value."""
    entry, _ = await _setup_chore(hass, icon_today="mdi:star", first_month="apr")
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)

    def suggested(data_schema: Any, name: str) -> dict[str, Any]:
        """Return the values that a section shows."""
        fields = next(v for k, v in data_schema.schema.items() if k.schema == name)
        return {
            key.schema: key.description["suggested_value"]
            for key in fields.schema.schema
        }

    display = suggested(result["data_schema"], "display")
    assert display["icon_today"] == "mdi:star"
    advanced = suggested(result["data_schema"], "advanced")
    assert advanced["forecast_dates"] == 5
    result = await options.async_configure(
        result["flow_id"],
        {"frequency": "every-n-days", "display": display, "advanced": advanced},
    )
    season = suggested(result["data_schema"], "season")
    assert season == {"first_month": "apr", "last_month": "dec"}


async def test_clear_a_field_in_a_section(hass: HomeAssistant) -> None:
    """An empty optional field removes the stored value."""
    entry, _ = await _setup_chore(hass, icon_today="mdi:star", hidden=True)
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(
        result["flow_id"], {"frequency": "every-n-days", **GENERAL}
    )
    await options.async_configure(result["flow_id"], DETAILS["days"])
    assert "icon_today" not in entry.options
    assert "hidden" not in entry.options


async def test_no_schedule_has_one_step(hass: HomeAssistant) -> None:
    """There are no details to enter without a schedule."""
    flow = hass.config_entries.flow
    result = await flow.async_init(const.DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(
        result["flow_id"], {"name": "Dishwasher", "frequency": "blank", **GENERAL}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.dishwasher") is not None


async def test_invalid_date_can_be_corrected(hass: HomeAssistant) -> None:
    """The form must show the error and accept a second try."""
    flow = hass.config_entries.flow
    result = await flow.async_init(const.DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(
        result["flow_id"], {"name": "Filter", "frequency": "every-n-years", **GENERAL}
    )
    result = await flow.async_configure(
        result["flow_id"], {"period": 1, "date": "31/12", **START}
    )
    assert result["errors"] == {"base": "month_day"}
    assert "month_day" in TRANSLATIONS["config"]["error"]
    result = await flow.async_configure(
        result["flow_id"], {"period": 1, "date": "12/31", **START}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_calendar_shows_the_notes(hass: HomeAssistant) -> None:
    """The notes are the description of the event."""
    today = dt_util.now().date().isoformat()
    await _setup_chore(hass, notes="Use the blue cloth", start_date=today)
    now = dt_util.now()
    events = await get_events(hass, now, now + timedelta(hours=1))
    assert [event["description"] for event in events] == ["Use the blue cloth"]
