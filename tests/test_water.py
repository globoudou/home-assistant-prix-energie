"""Water price resolution and dataset builder."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from custom_components.prix_energie.water import WaterDataError, resolve, trim

from .water_fixtures import DEP_91, SUMMARY

spec = importlib.util.spec_from_file_location(
    "build_water_prices", Path(__file__).parents[1] / "scripts" / "build_water_prices.py"
)
builder = importlib.util.module_from_spec(spec)
sys.modules["build_water_prices"] = builder
spec.loader.exec_module(builder)


def _resolve(area, sewerage=True, communes=DEP_91["communes"]):
    return resolve(trim(SUMMARY, communes, area, None, None), sewerage)


def test_commune_complete():
    result = _resolve("commune:91228")
    assert (result.drinking, result.sewerage, result.total) == (2.71, 2.73, 5.44)
    assert result.level == "commune"
    assert result.years == {"drinking": 2024, "sewerage": 2025}
    assert result.services["drinking"] == "Agglo — eau potable"


def test_commune_sewerage_falls_back_to_department():
    result = _resolve("commune:91001")
    assert (result.drinking, result.sewerage) == (2.2, 2.61)
    assert result.levels == {"drinking": "commune", "sewerage": "department"}
    assert result.level == "department"


def test_unknown_commune_uses_department_then_region():
    assert _resolve("commune:91999").levels == {"drinking": "department", "sewerage": "department"}
    no_dep = {**SUMMARY, "departments": {}}
    result = resolve(trim(no_dep, {}, "commune:91999", None, None), True)
    assert (result.drinking, result.level) == (2.34, "region")
    nothing = {**no_dep, "regions": {}}
    assert resolve(trim(nothing, {}, "commune:91999", None, None), True).level == "national"


def test_department_and_region_areas():
    dep = _resolve("department:91")
    assert (dep.total, dep.level) == (5.13, "department")
    reg = _resolve("region:11")
    assert (reg.total, reg.level) == (4.65, "region")


def test_without_sewerage():
    result = _resolve("commune:91228", sewerage=False)
    assert (result.sewerage, result.total) == (None, 2.71)


def test_invalid():
    with pytest.raises(WaterDataError):
        trim({"format": 2}, {}, "commune:91228", None, None)
    with pytest.raises(WaterDataError):
        trim(SUMMARY, {}, "city:91228", None, None)


# ------------------------------------------------------------------ builder

SERVICES_HEADER = [
    "Nom collectivité",
    "Id SISPEA de l'entité de gestion",
    "Nom de l'entité de gestion",
    "Distribution",
    "D102.0",
]
COMPO_HEADER = [
    "Code INSEE de la commune adhérente",
    "Population de la commune",
    "Identifiant SISPEA de l'entité de gestion à laquelle la commune adhère",
    "Population représentative",
    "Production",
    "Transfert",
    "Distribution",
]


def _year(dataset, year, services, compo):
    return dataset.add_year(
        "drinking",
        year,
        builder.parse_services([SERVICES_HEADER, *services], "D102.0", "Distribution"),
        builder.parse_composition([COMPO_HEADER, *compo], builder.MISSIONS["drinking"]),
    )


def test_builder_rules():
    dataset = builder.Dataset()
    _year(
        dataset,
        2023,
        [
            ["Agglo", "100.0", "eau potable", 1.0, 2.5],
            ["Syndicat prod", "200", "production", 0.0, 1.1],  # not a distribution service
            ["Erreur", "300", "eau potable", 1.0, 30.0],  # outlier
        ],
        [
            [1001.0, 800.0, 100.0, 5000.0, "Oui", "Oui", "Oui"],
            [1001.0, 800.0, 200.0, 90000.0, "Oui", "Non", "Non"],
            ["2A004", 70000.0, "300", 70000.0, "Oui", "Oui", "Oui"],
            [75101.0, 16000.0, 100.0, 5000.0, "Oui", "Oui", "Oui"],
        ],
    )
    assert dataset.communes["01001"]["drinking"].price == 2.5
    assert "2A004" not in dataset.communes  # only an implausible price
    assert dataset.communes["75056"]["drinking"].price == 2.5  # arrondissement -> Paris

    # A more recent year wins; a complete service beats a bigger partial one.
    _year(
        dataset,
        2024,
        [["Agglo", "100", "eau potable", 1.0, 2.6], ["Partiel", "400", "distribution", 1.0, 1.9]],
        [
            [1001.0, 820.0, 100.0, 5000.0, "Oui", "Oui", "Oui"],
            [1001.0, 820.0, 400.0, 80000.0, "Non", "Non", "Oui"],
        ],
    )
    value = dataset.communes["01001"]["drinking"]
    assert (value.price, value.year, value.service) == (2.6, 2024, "Agglo")
    assert dataset.communes["75056"]["drinking"].year == 2023  # not reported in 2024: kept
    assert dataset.population["01001"] == 820.0


def test_builder_averages_and_checks(monkeypatch):
    dataset = builder.Dataset()
    _year(
        dataset,
        2024,
        [["A", "1", "eau potable", 1.0, 2.0], ["B", "2", "eau potable", 1.0, 4.0]],
        [
            [91001.0, 1000.0, 1.0, 1000.0, "Oui", "Oui", "Oui"],
            [91002.0, 3000.0, 2.0, 3000.0, "Oui", "Oui", "Oui"],
        ],
    )
    assert dataset.averages(["91001", "91002"])["drinking"] == 3.5  # population-weighted
    with pytest.raises(builder.BuildError):
        dataset.build(builder.date(2026, 11, 28))  # far too few communes
    monkeypatch.setattr(builder, "MIN_COMMUNES", {"drinking": 1, "sewerage": 0})
    monkeypatch.setattr(builder, "NATIONAL_RANGE", (1.0, 8.0))
    monkeypatch.setattr(builder, "COMPETENCES", {"drinking": builder.COMPETENCES["drinking"]})
    summary, files = dataset.build(builder.date(2026, 11, 28))
    assert summary["departments"]["91"]["drinking"] == 3.5
    assert summary["regions"]["11"]["drinking"] == 3.5
    assert summary["department_region"]["91"] == "11"
    assert files["91"]["communes"]["91001"] == {
        "drinking": 2.0,
        "drinking_year": 2024,
        "drinking_service": "A",
    }
