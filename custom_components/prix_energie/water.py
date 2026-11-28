"""Water prices from the SISPEA dataset (pure functions, unit-testable).

The dataset (built by scripts/build_water_prices.py) gives, per commune, the
drinking water (D102.0) and sewerage (D204.0) prices TTC per m³ for 120 m³,
subscription included, and population-weighted averages per department,
region and for France.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .const import AREA_COMMUNE, AREA_DEPARTMENT, AREA_NATIONAL, AREA_REGION

COMPONENTS = ("drinking", "sewerage")
LEVEL_ORDER = (AREA_COMMUNE, AREA_DEPARTMENT, AREA_REGION, AREA_NATIONAL)


class WaterDataError(Exception):
    """The dataset is not usable."""


def split_area(area: str) -> tuple[str, str]:
    """'commune:91657' -> ('commune', '91657')."""
    kind, _, code = (area or "").partition(":")
    if kind not in (AREA_COMMUNE, AREA_DEPARTMENT, AREA_REGION) or not code:
        raise WaterDataError(f"invalid area {area!r}")
    return kind, code


def department_of(insee: str) -> str:
    """Department of a commune INSEE code."""
    return insee[:3] if insee.startswith("97") else insee[:2]


def trim(
    summary: dict[str, Any], communes: dict[str, Any], area: str, department: str | None, region: str | None
) -> dict[str, Any]:
    """Keep only what one configuration needs (stored in the cache)."""
    if summary.get("format") != 1 or "national" not in summary:
        raise WaterDataError("unknown dataset format")
    kind, code = split_area(area)
    if kind == AREA_COMMUNE:
        department = department or department_of(code)
    elif kind == AREA_DEPARTMENT:
        department = code
    else:
        region = code
    if department and not region:
        region = (summary.get("department_region") or {}).get(department)
    return {
        "generated": summary.get("generated"),
        "years": summary.get("years"),
        "national": summary["national"],
        "department": (summary.get("departments") or {}).get(department) if department else None,
        "region": (summary.get("regions") or {}).get(region) if region else None,
        "commune": communes.get(code) if kind == AREA_COMMUNE else None,
        "area": area,
    }


@dataclass
class WaterResult:
    """Resolved water price."""

    drinking: float | None = None
    sewerage: float | None = None
    levels: dict[str, str] = field(default_factory=dict)
    years: dict[str, int] = field(default_factory=dict)
    services: dict[str, str] = field(default_factory=dict)

    @property
    def total(self) -> float | None:
        """Price per m³ (drinking water + sewerage when included)."""
        parts = [v for v in (self.drinking, self.sewerage) if v is not None]
        if self.drinking is None:
            return None
        return round(sum(parts), 2)

    @property
    def level(self) -> str | None:
        """Least precise level used."""
        if not self.levels:
            return None
        return max(self.levels.values(), key=LEVEL_ORDER.index)


def resolve(trimmed: dict[str, Any], sewerage: bool) -> WaterResult:
    """Price for the configured area, each part falling back to a wider area."""
    kind, _ = split_area(trimmed["area"])
    chain = [
        (AREA_COMMUNE, trimmed.get("commune")),
        (AREA_DEPARTMENT, trimmed.get("department")),
        (AREA_REGION, trimmed.get("region")),
        (AREA_NATIONAL, trimmed.get("national")),
    ]
    chain = chain[LEVEL_ORDER.index(kind) :]
    result = WaterResult()
    for component in COMPONENTS if sewerage else ("drinking",):
        for level, values in chain:
            if values and values.get(component) is not None:
                setattr(result, component, float(values[component]))
                result.levels[component] = level
                if (year := values.get(f"{component}_year")) is not None:
                    result.years[component] = int(year)
                if service := values.get(f"{component}_service"):
                    result.services[component] = service
                break
    return result
