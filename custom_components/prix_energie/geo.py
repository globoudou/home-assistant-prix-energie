"""Commune lookup with the API Découpage administratif (geo.api.gouv.fr)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import GEO_API_URL

FIELDS = "nom,code,codesPostaux,codeDepartement,departement,codeRegion,region"
TIMEOUT = aiohttp.ClientTimeout(total=15)
_POSTCODE = re.compile(r"^\d{5}$")
_INSEE = re.compile(r"^(\d{5}|2[AB]\d{3})$", re.IGNORECASE)


class GeoError(Exception):
    """geo.api.gouv.fr cannot be reached."""


@dataclass(frozen=True)
class Commune:
    """A French commune."""

    code: str  # INSEE
    name: str
    postcodes: tuple[str, ...]
    department: str
    department_name: str
    region: str
    region_name: str

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> Commune:
        """Build from an API answer."""
        return cls(
            code=item["code"],
            name=item.get("nom", item["code"]),
            postcodes=tuple(item.get("codesPostaux") or ()),
            department=item.get("codeDepartement") or "",
            department_name=(item.get("departement") or {}).get("nom", ""),
            region=item.get("codeRegion") or "",
            region_name=(item.get("region") or {}).get("nom", ""),
        )

    @property
    def postcode(self) -> str:
        """Main postcode (the lowest)."""
        return min(self.postcodes) if self.postcodes else ""


async def _get(hass: HomeAssistant, params: dict[str, Any]) -> list[Commune]:
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            f"{GEO_API_URL}/communes", params={**params, "fields": FIELDS}, timeout=TIMEOUT
        ) as resp:
            resp.raise_for_status()
            items = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise GeoError(str(err)) from err
    return [Commune.from_api(i) for i in items if isinstance(i, dict) and i.get("code")]


async def async_search_communes(hass: HomeAssistant, text: str, limit: int = 12) -> list[Commune]:
    """Communes matching a name, a postcode or an INSEE code."""
    text = text.strip()
    if not text:
        return []
    if _POSTCODE.match(text):
        found = await _get(hass, {"codePostal": text})
        if found:
            return found
    if _INSEE.match(text):
        found = await _get(hass, {"code": text.upper()})
        if found:
            return found
    return await _get(hass, {"nom": text, "boost": "population", "limit": limit})


async def async_commune_at(hass: HomeAssistant, latitude: float, longitude: float) -> Commune | None:
    """Commune at a location (Home Assistant's home), None outside France."""
    found = await _get(hass, {"lat": latitude, "lon": longitude})
    return found[0] if found else None
