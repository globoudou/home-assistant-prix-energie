"""Config and options flow for Prix Énergie FR."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ELEC_OPTION,
    CONF_ELEC_POWER,
    CONF_ELEC_PRICE_BASE,
    CONF_ELEC_PRICE_HC,
    CONF_ELEC_PRICE_HP,
    CONF_ELEC_SOURCE,
    CONF_ELEC_SUBSCRIPTION,
    CONF_ENERGIES,
    CONF_GAS_COEF,
    CONF_GAS_PRICE,
    CONF_GAS_PROFILE,
    CONF_GAS_SOURCE,
    CONF_GAS_SUBSCRIPTION,
    CONF_HC_ENTITY,
    CONF_HC_SCHEDULE,
    CONF_WATER_AREA,
    CONF_WATER_AREA_NAME,
    CONF_WATER_DEPARTMENT,
    CONF_WATER_PRICE,
    CONF_WATER_REGION,
    CONF_WATER_SEARCH,
    CONF_WATER_SEWERAGE,
    CONF_WATER_SOURCE,
    CONF_WATER_SUBSCRIPTION,
    DEFAULT_GAS_COEF,
    DEFAULT_HC_SCHEDULE,
    DOMAIN,
    ENERGY_ELEC,
    ENERGY_GAS,
    ENERGY_WATER,
    GAS_COOKING,
    GAS_HEATING,
    OPTION_BASE,
    OPTION_HPHC,
    POWERS_KVA,
    SOURCE_CUSTOM,
    SOURCE_REGULATED,
)
from .geo import Commune, GeoError, async_commune_at, async_search_communes
from .schedule import ScheduleError, parse_schedule

ENERGY_STEPS = (ENERGY_ELEC, ENERGY_GAS, ENERGY_WATER)


def _select(options: list[str], key: str, multiple: bool = False) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            multiple=multiple,
            mode=selector.SelectSelectorMode.LIST,
        )
    )


def _number(step: float | str, unit: str, maximum: float = 10000) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0, max=maximum, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX
        )
    )


def _opt(key: str, defaults: dict[str, Any]) -> vol.Optional:
    """Optional field pre-filled only when a value exists."""
    if defaults.get(key) is not None:
        return vol.Optional(key, description={"suggested_value": defaults[key]})
    return vol.Optional(key)


def _energies_schema(d: dict[str, Any]) -> dict:
    return {
        vol.Required(CONF_ENERGIES, default=d.get(CONF_ENERGIES, [ENERGY_ELEC])): _select(
            list(ENERGY_STEPS), CONF_ENERGIES, multiple=True
        )
    }


def _elec_schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_ELEC_SOURCE, default=d.get(CONF_ELEC_SOURCE, SOURCE_REGULATED)): _select(
                [SOURCE_REGULATED, SOURCE_CUSTOM], CONF_ELEC_SOURCE
            ),
            vol.Required(CONF_ELEC_OPTION, default=d.get(CONF_ELEC_OPTION, OPTION_BASE)): _select(
                [OPTION_BASE, OPTION_HPHC], CONF_ELEC_OPTION
            ),
            vol.Required(CONF_ELEC_POWER, default=str(d.get(CONF_ELEC_POWER, 6))): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[str(p) for p in POWERS_KVA], mode=selector.SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Optional(CONF_HC_SCHEDULE, default=d.get(CONF_HC_SCHEDULE, DEFAULT_HC_SCHEDULE)): str,
            _opt(CONF_HC_ENTITY, d): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["sensor", "binary_sensor", "input_boolean"])
            ),
            _opt(CONF_ELEC_SUBSCRIPTION, d): _number(0.01, "€/an"),
            _opt(CONF_ELEC_PRICE_BASE, d): _number("any", "€/kWh", 5),
            _opt(CONF_ELEC_PRICE_HP, d): _number("any", "€/kWh", 5),
            _opt(CONF_ELEC_PRICE_HC, d): _number("any", "€/kWh", 5),
        }
    )


def _gas_schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_GAS_SOURCE, default=d.get(CONF_GAS_SOURCE, SOURCE_REGULATED)): _select(
                [SOURCE_REGULATED, SOURCE_CUSTOM], CONF_GAS_SOURCE
            ),
            vol.Required(CONF_GAS_PROFILE, default=d.get(CONF_GAS_PROFILE, GAS_HEATING)): _select(
                [GAS_COOKING, GAS_HEATING], CONF_GAS_PROFILE
            ),
            vol.Required(CONF_GAS_COEF, default=d.get(CONF_GAS_COEF, DEFAULT_GAS_COEF)): _number(
                0.01, "kWh/m³", 20
            ),
            _opt(CONF_GAS_SUBSCRIPTION, d): _number(0.01, "€/an"),
            _opt(CONF_GAS_PRICE, d): _number("any", "€/kWh", 5),
        }
    )


def _water_schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_WATER_SOURCE, default=d.get(CONF_WATER_SOURCE, SOURCE_REGULATED)): _select(
                [SOURCE_REGULATED, SOURCE_CUSTOM], CONF_WATER_SOURCE
            ),
            _opt(CONF_WATER_SEARCH, d): str,
            vol.Required(CONF_WATER_SEWERAGE, default=d.get(CONF_WATER_SEWERAGE, True)): bool,
            _opt(CONF_WATER_PRICE, d): _number("any", "€/m³", 50),
            _opt(CONF_WATER_SUBSCRIPTION, d): _number(0.01, "€/an"),
        }
    )


AREA_LABELS = {
    "fr": {
        "department": "Moyenne du département : {name} ({code})",
        "region": "Moyenne de la région : {name}",
    },
    "en": {"department": "Department average: {name} ({code})", "region": "Region average: {name}"},
}


def _area_options(communes: list[Commune], language: str) -> list[selector.SelectOptionDict]:
    """Communes found, then the averages of their departments and regions."""
    labels = AREA_LABELS.get(language.split("-")[0], AREA_LABELS["en"])
    options = [
        selector.SelectOptionDict(
            value=f"commune:{c.code}",
            label=f"{c.name} ({c.postcode or c.code}) · {c.department_name or c.department}",
        )
        for c in communes
    ]
    departments = {c.department: c for c in communes if c.department}
    regions = {c.region: c for c in communes if c.region}
    for code, c in list(departments.items())[:3]:
        options.append(
            selector.SelectOptionDict(
                value=f"department:{code}",
                label=labels["department"].format(name=c.department_name or code, code=code),
            )
        )
    for code, c in list(regions.items())[:2]:
        options.append(
            selector.SelectOptionDict(
                value=f"region:{code}", label=labels["region"].format(name=c.region_name or code)
            )
        )
    return options


def _validate_elec(data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if data.get(CONF_ELEC_OPTION) == OPTION_HPHC and not data.get(CONF_HC_ENTITY):
        try:
            parse_schedule(data.get(CONF_HC_SCHEDULE) or "")
        except ScheduleError:
            errors[CONF_HC_SCHEDULE] = "invalid_schedule"
    if data.get(CONF_ELEC_SOURCE) == SOURCE_CUSTOM:
        if data.get(CONF_ELEC_OPTION) == OPTION_BASE and data.get(CONF_ELEC_PRICE_BASE) is None:
            errors[CONF_ELEC_PRICE_BASE] = "price_required"
        if data.get(CONF_ELEC_OPTION) == OPTION_HPHC:
            for key in (CONF_ELEC_PRICE_HP, CONF_ELEC_PRICE_HC):
                if data.get(key) is None:
                    errors[key] = "price_required"
    return errors


def _validate_gas(data: dict[str, Any]) -> dict[str, str]:
    if data.get(CONF_GAS_SOURCE) == SOURCE_CUSTOM and data.get(CONF_GAS_PRICE) is None:
        return {CONF_GAS_PRICE: "price_required"}
    if not data.get(CONF_GAS_COEF):
        return {CONF_GAS_COEF: "invalid_coef"}
    return {}


class _StepsMixin:
    """Electricity / gas / water steps shared by config and options flows."""

    _data: dict[str, Any]

    def _next_energy(self, after: str | None) -> str | None:
        selected = self._data.get(CONF_ENERGIES, [])
        order = list(ENERGY_STEPS)
        start = order.index(after) + 1 if after else 0
        for energy in order[start:]:
            if energy in selected:
                return energy
        return None

    async def _goto(self, after: str | None) -> ConfigFlowResult:
        nxt = self._next_energy(after)
        if nxt is None:
            return await self._async_finish()
        return await getattr(self, f"async_step_{nxt}")()

    async def _async_finish(self) -> ConfigFlowResult:  # pragma: no cover - overridden
        raise NotImplementedError

    @staticmethod
    def _clean(user_input: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
        """Normalise and drop empty optional fields."""
        out = {k: v for k, v in user_input.items() if v not in ("", None)}
        if CONF_ELEC_POWER in out:
            out[CONF_ELEC_POWER] = int(out[CONF_ELEC_POWER])
        for key in keys:
            if key not in out:
                out[key] = None
        return out

    async def async_step_electricity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Electricity settings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._clean(
                user_input,
                (
                    CONF_HC_ENTITY,
                    CONF_ELEC_SUBSCRIPTION,
                    CONF_ELEC_PRICE_BASE,
                    CONF_ELEC_PRICE_HP,
                    CONF_ELEC_PRICE_HC,
                ),
            )
            errors = _validate_elec(data)
            if not errors:
                self._data.update(data)
                return await self._goto(ENERGY_ELEC)
            defaults = {**self._data, **data}
        else:
            defaults = self._data
        return self.async_show_form(step_id=ENERGY_ELEC, data_schema=_elec_schema(defaults), errors=errors)

    async def async_step_gas(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Gas settings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._clean(user_input, (CONF_GAS_SUBSCRIPTION, CONF_GAS_PRICE))
            errors = _validate_gas(data)
            if not errors:
                self._data.update(data)
                return await self._goto(ENERGY_GAS)
            defaults = {**self._data, **data}
        else:
            defaults = self._data
        return self.async_show_form(step_id=ENERGY_GAS, data_schema=_gas_schema(defaults), errors=errors)

    _communes: list[Commune]
    _home: Commune | None

    async def _home_commune(self) -> Commune | None:
        """Commune of the Home Assistant location, to pre-fill the search."""
        if not hasattr(self, "_home"):
            self._home = None
            hass = self.hass  # type: ignore[attr-defined]
            if hass.config.latitude or hass.config.longitude:
                try:
                    self._home = await async_commune_at(hass, hass.config.latitude, hass.config.longitude)
                except GeoError:
                    self._home = None
        return self._home

    async def async_step_water(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Water: source, commune search (pre-filled from the home location)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._clean(user_input, (CONF_WATER_SUBSCRIPTION, CONF_WATER_PRICE, CONF_WATER_SEARCH))
            if data[CONF_WATER_SOURCE] == SOURCE_CUSTOM:
                if data.get(CONF_WATER_PRICE) is None:
                    errors[CONF_WATER_PRICE] = "price_required"
                else:
                    data.pop(CONF_WATER_SEARCH, None)
                    self._data.update(data)
                    return await self._goto(ENERGY_WATER)
            else:
                search = data.pop(CONF_WATER_SEARCH, None)
                try:
                    if search:
                        self._communes = await async_search_communes(self.hass, search)  # type: ignore[attr-defined]
                    else:  # empty search: the commune of the home location
                        home = await self._home_commune()
                        self._communes = [home] if home else []
                except GeoError:
                    errors["base"] = "cannot_connect"
                else:
                    if not self._communes:
                        errors[CONF_WATER_SEARCH] = "no_commune"
                    else:
                        # The price comes with the subscription: none on top of it.
                        data[CONF_WATER_SUBSCRIPTION] = None
                        self._data.update(data)
                        return await self.async_step_water_area()
            defaults = {**self._data, **data, CONF_WATER_SEARCH: user_input.get(CONF_WATER_SEARCH)}
        else:
            defaults = dict(self._data)
            if not defaults.get(CONF_WATER_SEARCH):
                if defaults.get(CONF_WATER_AREA_NAME) and str(defaults.get(CONF_WATER_AREA, "")).startswith(
                    "commune:"
                ):
                    defaults[CONF_WATER_SEARCH] = defaults[CONF_WATER_AREA].split(":", 1)[1]
                elif home := await self._home_commune():
                    defaults[CONF_WATER_SEARCH] = home.postcode or home.name
        return self.async_show_form(step_id=ENERGY_WATER, data_schema=_water_schema(defaults), errors=errors)

    async def async_step_water_area(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Water: choose the commune, or a department / region average."""
        hass = self.hass  # type: ignore[attr-defined]
        options = _area_options(self._communes, hass.config.language or "en")
        if user_input is not None and user_input.get(CONF_WATER_AREA) in {o["value"] for o in options}:
            area = user_input[CONF_WATER_AREA]
            kind, code = area.split(":", 1)
            label = next(o["label"] for o in options if o["value"] == area)
            if kind == "commune":
                commune = next(c for c in self._communes if c.code == code)
                department, region = commune.department, commune.region
                label = label.split(" · ")[0]
            elif kind == "department":
                commune = next(c for c in self._communes if c.department == code)
                department, region = code, commune.region
            else:
                department, region = None, code
            self._data.update(
                {
                    CONF_WATER_AREA: area,
                    CONF_WATER_AREA_NAME: label,
                    CONF_WATER_DEPARTMENT: department,
                    CONF_WATER_REGION: region,
                }
            )
            return await self._goto(ENERGY_WATER)

        values = [o["value"] for o in options]
        home = await self._home_commune()
        default = next(
            (
                v
                for v in (self._data.get(CONF_WATER_AREA), f"commune:{home.code}" if home else None)
                if v in values
            ),
            values[0],
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_WATER_AREA, default=default): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
                )
            }
        )
        return self.async_show_form(step_id="water_area", data_schema=schema)


class PrixEnergieConfigFlow(_StepsMixin, ConfigFlow, domain=DOMAIN):
    """Initial setup."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._title = "Prix énergie"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Name and energies."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_ENERGIES):
                errors[CONF_ENERGIES] = "no_energy"
            else:
                self._title = user_input.get(CONF_NAME) or self._title
                self._data[CONF_ENERGIES] = user_input[CONF_ENERGIES]
                return await self._goto(None)
        schema = vol.Schema(
            {vol.Required(CONF_NAME, default=self._title): str, **_energies_schema(self._data)}
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def _async_finish(self) -> ConfigFlowResult:
        return self.async_create_entry(title=self._title, data=self._data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options flow."""
        return PrixEnergieOptionsFlow()


class PrixEnergieOptionsFlow(_StepsMixin, OptionsFlow):
    """Change prices and settings later."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Energies selection."""
        if not self._data:
            self._data = {**self.config_entry.data, **self.config_entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_ENERGIES):
                errors[CONF_ENERGIES] = "no_energy"
            else:
                self._data[CONF_ENERGIES] = user_input[CONF_ENERGIES]
                return await self._goto(None)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(_energies_schema(self._data)), errors=errors
        )

    async def _async_finish(self) -> ConfigFlowResult:
        return self.async_create_entry(data=self._data)
