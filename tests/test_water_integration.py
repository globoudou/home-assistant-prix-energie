"""Water: config flow with commune search, SISPEA dataset, Sunday refresh."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.prix_energie.const import DOMAIN, GEO_API_URL, WATER_DATA_URL

from .water_fixtures import DEP_91, GEO_HOME, GEO_SEARCH, SUMMARY

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

PRICE = "sensor.maison_eau_water_price"
LAT, LON = 48.6249, 2.4290


def _mock(aioclient_mock: AiohttpClientMocker, dep_status: int = 200) -> None:
    aioclient_mock.get(f"{GEO_API_URL}/communes?lat={LAT}&lon={LON}", json=GEO_HOME)
    aioclient_mock.get(f"{GEO_API_URL}/communes?codePostal=91000", json=GEO_HOME)
    aioclient_mock.get(f"{GEO_API_URL}/communes?nom=Abb", json=GEO_SEARCH)
    aioclient_mock.get(f"{GEO_API_URL}/communes", json=[])
    aioclient_mock.get(f"{WATER_DATA_URL}/summary.json", json=SUMMARY)
    if dep_status == 200:
        aioclient_mock.get(f"{WATER_DATA_URL}/dep/91.json", json=DEP_91)
    else:
        aioclient_mock.get(f"{WATER_DATA_URL}/dep/91.json", status=dep_status)


def _water_calls(aioclient_mock: AiohttpClientMocker) -> int:
    return sum(1 for _, url, _, _ in aioclient_mock.mock_calls if str(url).endswith("summary.json"))


async def _start_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Maison", "energies": ["water"]}
    )


def _suggested(result, key):
    for field in result["data_schema"].schema:
        if str(field) == key:
            return (field.description or {}).get("suggested_value")
    return None


async def test_flow_prefilled_from_home_location(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Search pre-filled with the home commune, which is selected by default."""
    hass.config.latitude, hass.config.longitude, hass.config.language = LAT, LON, "fr"
    _mock(aioclient_mock)
    result = await _start_flow(hass)
    assert result["step_id"] == "water"
    assert _suggested(result, "water_search") == "91000"

    # Empty search: the home commune is used directly.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_source": "regulated", "water_sewerage": True}
    )
    assert result["step_id"] == "water_area"
    selector = result["data_schema"].schema["water_area"]
    options = {o["value"]: o["label"] for o in selector.config["options"]}
    assert options == {
        "commune:91228": "Évry-Courcouronnes (91000) · Essonne",
        "department:91": "Moyenne du département : Essonne (91)",
        "region:11": "Moyenne de la région : Île-de-France",
    }
    default = next(k for k in result["data_schema"].schema if str(k) == "water_area").default()
    assert default == "commune:91228"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_area": "commune:91228"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["water_area"] == "commune:91228"
    assert result["data"]["water_area_name"] == "Évry-Courcouronnes (91000)"
    assert result["data"]["water_department"] == "91"
    assert result["data"]["water_region"] == "11"
    assert result["data"]["water_subscription"] is None
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entry_id = result["result"].entry_id
    price_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_water_price")
    state = hass.states.get(price_id)
    assert state.state == "5.44"
    assert state.attributes["level"] == "commune"
    assert state.attributes["drinking_water"] == 2.71
    assert state.attributes["sewerage"] == 2.73
    assert state.attributes["years"] == {"drinking": 2024, "sewerage": 2025}
    assert state.attributes["subscription_included"] is True
    # Included in the price: no subscription sensor.
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_water_subscription") is None


async def test_flow_search_and_department_average(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Search by name, choose the department average."""
    hass.config.latitude, hass.config.longitude = 0.0, 0.0  # no home location
    _mock(aioclient_mock)
    result = await _start_flow(hass)
    assert _suggested(result, "water_search") is None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_source": "regulated", "water_search": "zzz", "water_sewerage": True}
    )
    assert result["errors"] == {"water_search": "no_commune"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_source": "regulated", "water_search": "Abb", "water_sewerage": False}
    )
    assert len(result["data_schema"].schema["water_area"].config["options"]) == 4
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_area": "department:91"}
    )
    assert result["data"]["water_department"] == "91"
    await hass.async_block_till_done()
    state = hass.states.get(PRICE)
    assert state.state == "2.52"  # drinking water only
    assert state.attributes["level"] == "department"
    assert "sewerage" not in state.attributes


async def test_custom_price_requires_value(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    _mock(aioclient_mock)
    result = await _start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"water_source": "custom", "water_sewerage": True}
    )
    assert result["errors"] == {"water_price_m3": "price_required"}


async def test_commune_partly_missing_and_no_department_file(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Each part falls back on its own; a missing department file is not an error."""
    _mock(aioclient_mock, dep_status=404)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Maison",
        data={
            "energies": ["water"],
            "water_source": "regulated",
            "water_sewerage": True,
            "water_area": "commune:91228",
            "water_area_name": "Évry-Courcouronnes (91000)",
            "water_department": "91",
            "water_region": "11",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(PRICE)
    assert state.state == "5.13"
    assert state.attributes["level"] == "department"
    assert "last_errors" not in state.attributes


async def test_old_entries_keep_their_custom_price(hass: HomeAssistant) -> None:
    """Entries created before 1.4.0 had no water source: custom price."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Maison",
        data={"energies": ["water"], "water_price_m3": 4.1, "water_subscription": 60},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(PRICE).state == "4.1"
    assert hass.states.get("sensor.maison_eau_water_subscription").state == "60"


async def test_sunday_evening_refresh_and_stale(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    """Dataset read again on Sunday at 20:17 only; flagged stale after 3 weeks."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-11-28 12:00:00+01:00")  # Saturday
    _mock(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Maison",
        data={
            "energies": ["water"],
            "water_source": "regulated",
            "water_sewerage": True,
            "water_area": "commune:91228",
            "water_area_name": "Évry-Courcouronnes (91000)",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _water_calls(aioclient_mock) == 1

    # Saturday 20:17 and the 6-hourly updates: no new download.
    for target in ("2026-11-28 20:17:00+01:00", "2026-11-29 08:00:00+01:00"):
        freezer.move_to(target)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert _water_calls(aioclient_mock) == 1

    # Sunday 20:17: new download.
    freezer.move_to("2026-11-29 20:17:00+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _water_calls(aioclient_mock) == 2
    assert "stale" not in hass.states.get(PRICE).attributes

    # The workflow stopped: the dataset is not rebuilt for three weeks.
    freezer.tick(timedelta(days=22))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert _water_calls(aioclient_mock) == 3  # more than 8 days old: downloaded again
    assert hass.states.get(PRICE).attributes["stale"] is True
