"""Adds config flow for Chore Helper."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

import voluptuous as vol
from homeassistant.const import ATTR_HIDDEN, CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaCommonFlowHandler,
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaFlowMenuStep,
)

from . import const, helpers


SECTION_FIELDS = {
    const.SECTION_DISPLAY: (
        const.CONF_ICON_NORMAL,
        const.CONF_ICON_TOMORROW,
        const.CONF_ICON_TODAY,
        const.CONF_ICON_OVERDUE,
        ATTR_HIDDEN,
        const.CONF_SHOW_OVERDUE_TODAY,
    ),
    const.SECTION_ADVANCED: (const.CONF_FORECAST_DATES, const.CONF_MANUAL),
    const.SECTION_MONTH: (const.CONF_FORCE_WEEK_NUMBERS, const.CONF_DUE_DATE_OFFSET),
    const.SECTION_SEASON: (const.CONF_FIRST_MONTH, const.CONF_LAST_MONTH),
}


async def _validate_general(
    handler: SchemaCommonFlowHandler, data: dict[str, Any]
) -> dict[str, Any]:
    """Validate the first step."""
    return _flatten_sections(handler, data)


async def _validate_detail(
    handler: SchemaCommonFlowHandler, data: dict[str, Any]
) -> dict[str, Any]:
    """Validate the second step."""
    if data.get(const.CONF_DAY_OF_MONTH, 1) < 1:
        data[const.CONF_DAY_OF_MONTH] = None

    if const.CONF_DATE in data:
        if data[const.CONF_DATE] in ("", "0", "0/0"):
            data[const.CONF_DATE] = None
        else:
            try:
                helpers.month_day_text(data[const.CONF_DATE])
            except vol.Invalid as exc:
                raise SchemaFlowError("month_day") from exc

    # The option "None"
    for key in (const.CONF_WEEKDAY_ORDER_NUMBER, const.CONF_CHORE_DAY):
        if data.get(key) == "0":
            data[key] = None
    return _flatten_sections(handler, data)


def _flatten_sections(
    handler: SchemaCommonFlowHandler, data: dict[str, Any]
) -> dict[str, Any]:
    """Store the fields of a section next to the other options.

    The base class removes the value of an emptied field, but not in a section.
    """
    result = {key: value for key, value in data.items() if key not in SECTION_FIELDS}
    for name, fields in SECTION_FIELDS.items():
        if name in data:
            for field in fields:
                if field not in data[name]:
                    handler.options.pop(field, None)
            result.update(data[name])
    return result


def required(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Required:
    """Return vol.Required."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Required(key)
    return vol.Required(key, description={"suggested_value": suggested_value})


def optional(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Optional:
    """Return vol.Optional."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": suggested_value})


def _section(fields: dict[vol.Marker, Any]) -> section:
    """Return a section that is closed until the user opens it."""
    return section(vol.Schema(fields), {"collapsed": True})


def _general_schema(options: dict[str, Any]) -> dict[vol.Marker, Any]:
    """Create the fields of the first step."""
    return {
        required(
            const.CONF_FREQUENCY, options, const.DEFAULT_FREQUENCY
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=const.FREQUENCY_OPTIONS,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        optional(const.CONF_NOTES, options): selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)
        ),
        vol.Required(const.SECTION_DISPLAY): _section(
            {
                optional(
                    const.CONF_ICON_NORMAL, options, const.DEFAULT_ICON_NORMAL
                ): selector.IconSelector(),
                optional(
                    const.CONF_ICON_TOMORROW, options, const.DEFAULT_ICON_TOMORROW
                ): selector.IconSelector(),
                optional(
                    const.CONF_ICON_TODAY, options, const.DEFAULT_ICON_TODAY
                ): selector.IconSelector(),
                optional(
                    const.CONF_ICON_OVERDUE, options, const.DEFAULT_ICON_OVERDUE
                ): selector.IconSelector(),
                optional(ATTR_HIDDEN, options, False): selector.BooleanSelector(),
                optional(
                    const.CONF_SHOW_OVERDUE_TODAY,
                    options,
                    const.DEFAULT_SHOW_OVERDUE_TODAY,
                ): selector.BooleanSelector(),
            }
        ),
        vol.Required(const.SECTION_ADVANCED): _section(
            {
                optional(
                    const.CONF_FORECAST_DATES, options, const.DEFAULT_FORECAST_DATES
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=100,
                        mode=selector.NumberSelectorMode.BOX,
                        step=1,
                    )
                ),
                optional(const.CONF_MANUAL, options, False): selector.BooleanSelector(),
            }
        ),
    }


async def general_config_schema(handler: SchemaCommonFlowHandler) -> vol.Schema:
    """Generate the first step for a new chore."""
    return vol.Schema(
        {
            required(CONF_NAME, handler.options): selector.TextSelector(),
            **_general_schema(handler.options),
        }
    )


async def general_options_schema(handler: SchemaCommonFlowHandler) -> vol.Schema:
    """Generate the first step for an existing chore."""
    return vol.Schema(_general_schema(handler.options))


async def detail_schema(handler: SchemaCommonFlowHandler) -> vol.Schema:
    """Generate the second step, with the fields of the selected frequency."""
    options = handler.options
    frequency = options[const.CONF_FREQUENCY]
    if frequency in const.BLANK_FREQUENCY:
        return vol.Schema({})

    monthly = frequency in const.MONTHLY_FREQUENCY
    schema: dict[vol.Marker, Any] = {
        required(const.CONF_PERIOD, options, 1): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=1000,
                mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement=frequency.rsplit("-", 1)[1],
            )
        )
    }

    if frequency in const.YEARLY_FREQUENCY:
        schema[optional(const.CONF_DATE, options)] = selector.TextSelector()

    if monthly:
        schema[optional(const.CONF_DAY_OF_MONTH, options)] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0, max=31, mode=selector.NumberSelectorMode.BOX
            )
        )
        schema[optional(const.CONF_WEEKDAY_ORDER_NUMBER, options)] = (
            selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=const.ORDER_OPTIONS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
        )

    if monthly or frequency in const.WEEKLY_FREQUENCY:
        schema[optional(const.CONF_CHORE_DAY, options)] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=const.WEEKDAY_OPTIONS,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )

    schema[required(const.CONF_START_DATE, options, helpers.now().date())] = (
        selector.DateSelector()
    )

    if monthly:
        schema[vol.Required(const.SECTION_MONTH)] = _section(
            {
                optional(
                    const.CONF_FORCE_WEEK_NUMBERS, options
                ): selector.BooleanSelector(),
                optional(
                    const.CONF_DUE_DATE_OFFSET, options, 0
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=-7,
                        max=7,
                        mode=selector.NumberSelectorMode.SLIDER,
                        unit_of_measurement="days",
                    )
                ),
            }
        )

    if frequency not in const.YEARLY_FREQUENCY:
        months = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=const.MONTH_OPTIONS, mode=selector.SelectSelectorMode.DROPDOWN
            )
        )
        schema[vol.Required(const.SECTION_SEASON)] = _section(
            {
                optional(
                    const.CONF_FIRST_MONTH, options, const.DEFAULT_FIRST_MONTH
                ): months,
                optional(
                    const.CONF_LAST_MONTH, options, const.DEFAULT_LAST_MONTH
                ): months,
            }
        )
    return vol.Schema(schema)


async def next_step(options: dict[str, Any]) -> str | None:
    """Skip the second step for a chore without a schedule."""
    if options[const.CONF_FREQUENCY] in const.BLANK_FREQUENCY:
        return None
    return "detail"


async def _detail_placeholders(handler: SchemaCommonFlowHandler) -> dict[str, str]:
    """Show the selected frequency above the second step."""
    frequency = handler.options[const.CONF_FREQUENCY]
    labels = {option["value"]: option["label"] for option in const.FREQUENCY_OPTIONS}
    return {"frequency": labels[frequency]}


DETAIL_STEP = SchemaFlowFormStep(
    detail_schema,
    validate_user_input=_validate_detail,
    description_placeholders=_detail_placeholders,
)
CONFIG_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = {
    "user": SchemaFlowFormStep(
        general_config_schema,
        validate_user_input=_validate_general,
        next_step=next_step,
    ),
    "detail": DETAIL_STEP,
}
OPTIONS_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = {
    "init": SchemaFlowFormStep(
        general_options_schema,
        validate_user_input=_validate_general,
        next_step=next_step,
    ),
    "detail": DETAIL_STEP,
}


# mypy: ignore-errors
class ChoreHelperConfigFlowHandler(SchemaConfigFlowHandler, domain=const.DOMAIN):
    """Handle a config or options flow for Chore Helper."""

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW
    # Reload the entry when the options change. Requires HA >= 2025.10 and is
    # mutually exclusive with a config entry update listener.
    options_flow_reloads = True
    VERSION = const.CONFIG_VERSION

    @callback
    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return config entry title.

        The options parameter contains config entry options, which is the union of user
        input from the config flow steps.
        """
        return cast(str, options["name"]) if "name" in options else ""
