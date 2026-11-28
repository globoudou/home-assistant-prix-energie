#!/usr/bin/env python3
"""Build the water price dataset used by the Prix Énergie FR integration.

Source: open data of the French observatory of water services (SISPEA,
https://www.services.eaufrance.fr/pro/telechargement, Licence Ouverte):

* ``openData/SISPEA_FR_<year>_<AEP|AC>.zip``: one line per management entity
  (service) with its indicators, D102.0 (drinking water) and D204.0
  (sewerage): price TTC per m³ for 120 m³, subscription included;
* ``serviceMembers/CompositionCommunaleServices_<AEP|AC>_<year>.zip``: which
  commune belongs to which service.

For every commune the most recent exercise with a published, plausible value
is kept (services report a year late). Averages per department, region and
for France are weighted by population.

Output (``--out``):

* ``summary.json``: averages and metadata;
* ``dep/<department>.json``: communes of a department.

Usage::

    python scripts/build_water_prices.py --out out            # download
    python scripts/build_water_prices.py --input-dir dl --out out
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

_LOGGER = logging.getLogger("water_prices")

BASE_URL = "https://www.services.eaufrance.fr/documents"
SOURCE_PAGE = "https://www.services.eaufrance.fr/pro/telechargement"
FORMAT_VERSION = 1

COMPETENCES = {
    # competence: (file suffix, indicator, mission column that must be set)
    "drinking": ("AEP", "D102.0", "Distribution"),
    "sewerage": ("AC", "D204.0", "Collecte"),
}
# Missions of a complete service (composition files): preferred when a commune
# belongs to several services.
MISSIONS = {
    "drinking": ("Production", "Transfert", "Distribution"),
    "sewerage": ("Collecte", "Transport", "Dépollution"),
}
PRICE_MIN, PRICE_MAX = 0.3, 15.0  # €/m³: outside is a data entry error

# Paris, Lyon and Marseille: arrondissements -> commune.
ARRONDISSEMENTS = {
    **{f"751{n:02d}": "75056" for n in range(1, 21)},
    **{f"6938{n}": "69123" for n in range(1, 10)},
    **{f"132{n:02d}": "13055" for n in range(1, 17)},
}

REGIONS = {
    "84": ["01", "03", "07", "15", "26", "38", "42", "43", "63", "69", "73", "74"],
    "27": ["21", "25", "39", "58", "70", "71", "89", "90"],
    "53": ["22", "29", "35", "56"],
    "24": ["18", "28", "36", "37", "41", "45"],
    "94": ["2A", "2B"],
    "44": ["08", "10", "51", "52", "54", "55", "57", "67", "68", "88"],
    "32": ["02", "59", "60", "62", "80"],
    "11": ["75", "77", "78", "91", "92", "93", "94", "95"],
    "28": ["14", "27", "50", "61", "76"],
    "75": ["16", "17", "19", "23", "24", "33", "40", "47", "64", "79", "86", "87"],
    "76": ["09", "11", "12", "30", "31", "32", "34", "46", "48", "65", "66", "81", "82"],
    "52": ["44", "49", "53", "72", "85"],
    "93": ["04", "05", "06", "13", "83", "84"],
    "01": ["971"],
    "02": ["972"],
    "03": ["973"],
    "04": ["974"],
    "06": ["976"],
}
DEPARTMENT_REGION = {dep: reg for reg, deps in REGIONS.items() for dep in deps}

# Sanity checks before publishing (a broken extraction must not replace good data).
MIN_COMMUNES = {"drinking": 20000, "sewerage": 12000}
NATIONAL_RANGE = (1.0, 8.0)


class BuildError(Exception):
    """The dataset is not good enough to be published."""


# --------------------------------------------------------------------------- io


def _download(url: str, attempts: int = 3) -> bytes:
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "prix-energie-water-builder"})
            with urllib.request.urlopen(req, timeout=300) as resp:
                return resp.read()
        except urllib.error.HTTPError as err:
            if err.code == 404:
                raise
            _LOGGER.warning("%s: HTTP %s (attempt %s)", url, err.code, attempt)
        except (urllib.error.URLError, TimeoutError) as err:
            _LOGGER.warning("%s: %s (attempt %s)", url, err, attempt)
        time.sleep(10 * attempt)
    raise BuildError(f"cannot download {url}")


def _rows_from_zip(raw: bytes) -> list[list]:
    """First data sheet of the single workbook inside a zip."""
    from python_calamine import CalamineWorkbook

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith((".xls", ".xlsx", ".ods")))
        data = archive.read(name)
    workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))
    sheets = workbook.sheet_names
    sheet = next((s for s in sheets if s.startswith("Entités de gestion")), None)
    if sheet is None:
        sheet = next(s for s in sheets if s.startswith("Adhérents"))
    return workbook.get_sheet_by_name(sheet).to_python()


def _source(year: int, suffix: str, kind: str, input_dir: Path | None) -> bytes | None:
    name = (
        f"SISPEA_FR_{year}_{suffix}.zip"
        if kind == "services"
        else f"CompositionCommunaleServices_{suffix}_{year}.zip"
    )
    if input_dir is not None:
        path = input_dir / name
        return path.read_bytes() if path.exists() else None
    folder = "openData" if kind == "services" else "serviceMembers"
    try:
        return _download(f"{BASE_URL}/{folder}/{name}")
    except urllib.error.HTTPError:
        return None


# ---------------------------------------------------------------------- parsing


def _records(rows: list[list]) -> Iterator[dict]:
    header = [str(h).strip() for h in rows[0]]
    for row in rows[1:]:
        yield dict(zip(header, row, strict=False))


def _find(record_keys: Iterable[str], start: str) -> str:
    for key in record_keys:
        if key.startswith(start):
            return key
    raise BuildError(f"column {start!r} not found")


def _number(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            return float(value.replace(",", ".").replace(" ", "").replace(" ", ""))
        except ValueError:
            return None
    return None


def _insee(value) -> str | None:
    if isinstance(value, float):
        value = str(int(value))
    if not isinstance(value, str) or not value.strip() or value.strip() == "-":
        return None
    code = value.strip().upper()
    if code.endswith(".0"):
        code = code[:-2]
    code = code.zfill(5)
    return ARRONDISSEMENTS.get(code, code)


def _id(value) -> str | None:
    if isinstance(value, float):
        return str(int(value))
    if isinstance(value, str) and value.strip() and value.strip() != "-":
        return value.strip().removesuffix(".0")
    return None


def department_of(insee: str) -> str:
    """Department code of a commune INSEE code."""
    return insee[:3] if insee.startswith("97") else insee[:2]


@dataclass
class Service:
    """A management entity with a usable price."""

    name: str
    price: float


@dataclass
class CommuneValue:
    """Price of one competence for one commune."""

    price: float
    year: int
    service: str
    weight: float  # population represented, to choose between services
    complete: bool = True  # the service has every mission of the competence


def parse_services(rows: list[list], indicator: str, mission: str) -> dict[str, Service]:
    """Services with a plausible published price, by SISPEA id."""
    records = _records(rows)
    first = next(records, None)
    if first is None:
        return {}
    keys = list(first)
    k_id = _find(keys, "Id SISPEA de l'entité de gestion")
    k_name = _find(keys, "Nom de l'entité de gestion")
    k_coll = _find(keys, "Nom collectivité")
    k_price = indicator if indicator in keys else _find(keys, indicator)
    k_mission = mission if mission in keys else None
    services: dict[str, Service] = {}
    for record in [first, *records]:
        if k_mission and _number(record.get(k_mission)) == 0:
            continue
        price = _number(record.get(k_price))
        sid = _id(record.get(k_id))
        if sid is None or price is None or not PRICE_MIN <= price <= PRICE_MAX:
            continue
        name = str(record.get(k_coll) or "").strip()
        service_name = str(record.get(k_name) or "").strip()
        if service_name and service_name.lower() not in ("eau potable", "assainissement collectif"):
            name = f"{name} — {service_name}" if name else service_name
        services[sid] = Service(name=name, price=round(price, 2))
    return services


def parse_composition(
    rows: list[list], missions: tuple[str, ...] = ()
) -> Iterator[tuple[str, str, float, float, bool]]:
    """(commune INSEE, service id, commune population, service population, complete service)."""
    records = _records(rows)
    first = next(records, None)
    if first is None:
        return
    keys = list(first)
    k_insee = _find(keys, "Code INSEE de la commune")
    k_service = _find(keys, "Identifiant SISPEA de l'entité de gestion")
    k_pop = _find(keys, "Population de la commune")
    k_rep = _find(keys, "Population représentative")
    k_missions = [k for k in keys if k.strip() in missions]
    for record in [first, *records]:
        insee, sid = _insee(record.get(k_insee)), _id(record.get(k_service))
        if insee and sid:
            complete = all(str(record.get(k)).strip().lower() == "oui" for k in k_missions)
            yield insee, sid, _number(record.get(k_pop)) or 0.0, _number(record.get(k_rep)) or 0.0, complete


# --------------------------------------------------------------------- building


@dataclass
class Dataset:
    """Everything that is published."""

    communes: dict[str, dict[str, CommuneValue]] = field(default_factory=dict)
    population: dict[str, float] = field(default_factory=dict)
    years: dict[str, list[int]] = field(default_factory=dict)

    def add_year(
        self,
        competence: str,
        year: int,
        services: dict[str, Service],
        composition: Iterable[tuple[str, str, float, float, bool]],
    ) -> int:
        """Merge one exercise; a more recent year wins. Returns communes added/updated."""
        best: dict[str, CommuneValue] = {}
        year_population: dict[str, float] = {}
        for insee, sid, pop, rep, complete in composition:
            # One line per (commune, service): same population on each line.
            year_population[insee] = max(year_population.get(insee, 0.0), pop)
            service = services.get(sid)
            if service is None:
                continue
            candidate = CommuneValue(service.price, year, service.name, rep, complete)
            current = best.get(insee)
            if current is None or (candidate.complete, candidate.weight) > (current.complete, current.weight):
                best[insee] = candidate
        # Exercises are merged oldest first: keep the latest population.
        self.population.update({k: v for k, v in year_population.items() if v})
        updated = 0
        for insee, value in best.items():
            slot = self.communes.setdefault(insee, {})
            if competence not in slot or slot[competence].year < year:
                slot[competence] = value
                updated += 1
        self.years.setdefault(competence, []).append(year)
        return updated

    def averages(self, codes: Iterable[str]) -> dict:
        """Population-weighted averages of a set of communes."""
        out: dict = {}
        for competence in COMPETENCES:
            total = weight = 0.0
            count = 0
            years: dict[int, int] = {}
            for insee in codes:
                value = self.communes.get(insee, {}).get(competence)
                if value is None:
                    continue
                pop = self.population.get(insee) or 1.0
                total += value.price * pop
                weight += pop
                count += 1
                years[value.year] = years.get(value.year, 0) + 1
            if count:
                out[competence] = round(total / weight, 2)
                out[f"{competence}_communes"] = count
                out[f"{competence}_year"] = max(years, key=years.get)
        return out

    def build(self, today: date) -> tuple[dict, dict[str, dict]]:
        """(summary, {department: communes})."""
        for competence, minimum in MIN_COMMUNES.items():
            count = sum(1 for v in self.communes.values() if competence in v)
            if count < minimum:
                raise BuildError(f"only {count} communes with a {competence} price (< {minimum})")
        by_dep: dict[str, list[str]] = {}
        for insee in self.communes:
            by_dep.setdefault(department_of(insee), []).append(insee)

        national = self.averages(self.communes)
        for competence in COMPETENCES:
            if not NATIONAL_RANGE[0] <= national.get(competence, 0) <= NATIONAL_RANGE[1]:
                raise BuildError(f"implausible national {competence} average: {national.get(competence)}")

        departments = {dep: self.averages(codes) for dep, codes in sorted(by_dep.items())}
        regions = {}
        for region, deps in REGIONS.items():
            codes = [c for dep in deps for c in by_dep.get(dep, [])]
            if codes:
                regions[region] = self.averages(codes)

        summary = {
            "format": FORMAT_VERSION,
            "generated": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "date": today.isoformat(),
            "source": SOURCE_PAGE,
            "licence": "Licence Ouverte / Open Licence (SISPEA, Office français de la biodiversité)",
            "unit": "EUR/m3 TTC for 120 m3 per year, subscription included (D102.0, D204.0)",
            "years": {k: sorted(set(v)) for k, v in self.years.items()},
            "national": national,
            "regions": regions,
            "departments": departments,
            "department_region": {dep: DEPARTMENT_REGION.get(dep) for dep in departments},
        }
        files: dict[str, dict] = {}
        for dep, codes in by_dep.items():
            communes = {}
            for insee in sorted(codes):
                entry: dict = {}
                for competence, value in self.communes[insee].items():
                    entry[competence] = value.price
                    entry[f"{competence}_year"] = value.year
                    entry[f"{competence}_service"] = value.service
                communes[insee] = entry
            files[dep] = {"format": FORMAT_VERSION, "department": dep, "communes": communes}
        return summary, files


def build_dataset(years: list[int], input_dir: Path | None) -> Dataset:
    """Load the given exercises (oldest first) for both competences."""
    dataset = Dataset()
    for year in sorted(years):
        for competence, (suffix, indicator, mission) in COMPETENCES.items():
            services_raw = _source(year, suffix, "services", input_dir)
            members_raw = _source(year, suffix, "members", input_dir)
            if services_raw is None or members_raw is None:
                _LOGGER.info("%s %s: not published, skipped", competence, year)
                continue
            services = parse_services(_rows_from_zip(services_raw), indicator, mission)
            members = parse_composition(_rows_from_zip(members_raw), MISSIONS[competence])
            updated = dataset.add_year(competence, year, services, members)
            _LOGGER.info(
                "%s %s: %s services with a price, %s communes", competence, year, len(services), updated
            )
    return dataset


def write(out: Path, summary: dict, files: dict[str, dict]) -> None:
    """Write the output tree."""
    (out / "dep").mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, separators=(",", ":")) + "\n")
    for dep, content in files.items():
        (out / "dep" / f"{dep}.json").write_text(
            json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n"
        )


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--input-dir", type=Path, help="use already downloaded zip files")
    parser.add_argument("--years", type=int, nargs="*", help="exercises (default: the last three)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    today = date.today()
    years = args.years or [today.year - 3, today.year - 2, today.year - 1]
    try:
        summary, files = build_dataset(years, args.input_dir).build(today)
    except BuildError as err:
        _LOGGER.error("Not published: %s", err)
        return 1
    write(args.out, summary, files)
    nat = summary["national"]
    _LOGGER.info(
        "Done: %s departments, national drinking %s €/m³ (%s communes), sewerage %s €/m³ (%s communes)",
        len(files),
        nat["drinking"],
        nat["drinking_communes"],
        nat["sewerage"],
        nat["sewerage_communes"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
