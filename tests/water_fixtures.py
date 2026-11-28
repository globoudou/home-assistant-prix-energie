"""Water dataset samples (format of scripts/build_water_prices.py)."""

SUMMARY = {
    "format": 1,
    "generated": "2026-11-28T17:30:00+00:00",
    "years": {"drinking": [2023, 2024, 2025], "sewerage": [2023, 2024, 2025]},
    "national": {"drinking": 2.51, "drinking_year": 2025, "sewerage": 2.41, "sewerage_year": 2025},
    "regions": {"11": {"drinking": 2.34, "drinking_year": 2025, "sewerage": 2.31, "sewerage_year": 2025}},
    "departments": {"91": {"drinking": 2.52, "drinking_year": 2025, "sewerage": 2.61, "sewerage_year": 2025}},
    "department_region": {"91": "11"},
}

DEP_91 = {
    "format": 1,
    "department": "91",
    "communes": {
        "91228": {
            "drinking": 2.71,
            "drinking_year": 2024,
            "drinking_service": "Agglo — eau potable",
            "sewerage": 2.73,
            "sewerage_year": 2025,
            "sewerage_service": "Syndicat assainissement",
        },
        "91001": {"drinking": 2.2, "drinking_year": 2025, "drinking_service": "Régie"},
    },
}

GEO_HOME = [
    {
        "nom": "Évry-Courcouronnes",
        "code": "91228",
        "codesPostaux": ["91000", "91080"],
        "codeDepartement": "91",
        "departement": {"code": "91", "nom": "Essonne"},
        "codeRegion": "11",
        "region": {"code": "11", "nom": "Île-de-France"},
    }
]
GEO_SEARCH = [
    *GEO_HOME,
    {
        "nom": "Abbéville-la-Rivière",
        "code": "91001",
        "codesPostaux": ["91150"],
        "codeDepartement": "91",
        "departement": {"code": "91", "nom": "Essonne"},
        "codeRegion": "11",
        "region": {"code": "11", "nom": "Île-de-France"},
    },
]
