"""Sample data shaped like the real sources."""

TRVE_BASE_CSV = """DATE_DEBUT;DATE_FIN;P_SOUSCRITE;PART_FIXE_HT;PART_FIXE_TTC;PART_VARIABLE_HT;PART_VARIABLE_TTC
01/02/2025;31/07/2025;6;141,12;180,72;0,1269;0,2016
01/08/2025;31/01/2026;6;146,04;186,24;0,1265;0,1952
01/02/2026;;6;150,00;191,52;0,1300;0,1940
01/02/2026;;9;180,00;232,08;0,1300;0,1940
;;;;;;
"""

TRVE_HPHC_CSV = """DATE_DEBUT;DATE_FIN;P_SOUSCRITE;PART_FIXE_HT;PART_FIXE_TTC;PART_VARIABLE_HC_HT;PART_VARIABLE_HC_TTC;PART_VARIABLE_HP_HT;PART_VARIABLE_HP_TTC
01/08/2025;31/01/2026;6;150,00;196,68;0,1000;0,1635;0,1300;0,2081
01/02/2026;;6;155,00;201,48;0,1010;0,1620;0,1320;0,2068
"""

PRVG_HTML = """<html><body>
<h2>Prix repère de vente de gaz naturel pour le mois d'octobre 2026</h2>
<table>
<tr><th></th><th colspan="2">Cuisson/eau chaude</th><th colspan="2">Chauffage</th></tr>
<tr><th></th><th>HT</th><th>TTC</th><th>HT</th><th>TTC</th></tr>
<tr><td>Abonnement (€/an)</td><td>110,00</td><td>149,80</td><td>250,00</td><td>357,10</td></tr>
<tr><td>Prix par kWh moyen (€/kWh)</td><td>0,14000</td><td>0,18800</td><td>0,11300</td><td>0,15500</td></tr>
<tr><td>Prix par kWh fourchette basse</td><td>0,13800</td><td>0,18560</td><td>0,10665</td><td>0,14798</td></tr>
</table>
<h2>Prix repère pour le mois de novembre 2026</h2>
<table>
<tr><th></th><th colspan="2">Cuisson/eau chaude</th><th colspan="2">Chauffage</th></tr>
<tr><th></th><th>HT</th><th>TTC</th><th>HT</th><th>TTC</th></tr>
<tr><td>Abonnement (€/an)</td><td>112,84</td><td>152,46</td><td>252,04</td><td>360,79</td></tr>
<tr><td>Prix par kWh moyen (€/kWh)</td><td>0,14190</td><td>0,19027</td><td>0,11467</td><td>0,15760</td></tr>
</table>
</body></html>"""

DATASET_JSON = {
    "resources": [
        {
            "title": "Option Base",
            "format": "csv",
            "url": "https://example.test/base.csv",
            "last_modified": "2026-02-01",
        },
        {
            "title": "Option HPHC",
            "format": "csv",
            "url": "https://example.test/hphc.csv",
            "last_modified": "2026-02-01",
        },
        {
            "title": "Option Tempo",
            "format": "csv",
            "url": "https://example.test/tempo.csv",
            "last_modified": "2026-02-01",
        },
    ]
}


# --- CRE open data workbook (OPEN_DATA_GRDF.xlsx), three plausible layouts ---
from datetime import date as _date  # noqa: E402

from .xlsx_builder import build_xlsx, serial  # noqa: E402

OCT, NOV = serial(_date(2026, 10, 1)), serial(_date(2026, 11, 1))

# Layout 1: one block per month on "Historique grilles", like the web page.
PRVG_XLSX_BLOCKS = build_xlsx(
    {
        "Lisez-moi": [["Données relatives à la construction du prix repère de vente de gaz"]],
        "Historique grilles": [
            ["Historique des grilles du prix repère, zone GRDF"],
            [],
            ["Grille au", OCT],
            [None, "Cuisson/eau chaude", None, "Chauffage", None],
            [None, "HT", "TTC", "HT", "TTC"],
            ["Abonnement (€/an)", 110.0, 149.8, 250.0, 357.1],
            ["Prix par kWh moyen (€/kWh)", 0.14, 0.188, 0.113, 0.155],
            ["Prix par kWh fourchette basse (€/kWh)", 0.138, 0.1856, 0.10665, 0.14798],
            [],
            ["Grille au 1er novembre 2026"],
            [None, "Cuisson/eau chaude", None, "Chauffage", None],
            [None, "HT", "TTC", "HT", "TTC"],
            ["Abonnement (€/an)", 112.84, 152.46, 252.04, 360.79],
            ["Prix par kWh moyen (€/kWh)", 0.1419, 0.19027, 0.11467, 0.1576],
        ],
    }
)

# Layout 2: one line per month, two header levels, €/MWh, inline strings.
PRVG_XLSX_COLUMNS = build_xlsx(
    {
        "Historique grilles": [
            ["Date d'application", "Cuisson / eau chaude (B0)", None, None, None, "Chauffage (B1)"],
            [
                None,
                "Abonnement HT (€/an)",
                "Abonnement TTC (€/an)",
                "Part variable moyenne HT (€/MWh)",
                "Part variable moyenne TTC (€/MWh)",
                "Abonnement HT (€/an)",
                "Abonnement TTC (€/an)",
                "Part variable moyenne HT (€/MWh)",
                "Part variable moyenne TTC (€/MWh)",
            ],
            [OCT, 110.0, 149.8, 140.0, 188.0, 250.0, 357.1, 113.0, 155.0],
            [NOV, 112.84, 152.46, 141.9, 190.27, 252.04, 360.79, 114.67, 157.6],
        ]
    },
    shared_strings=False,
)

# Layout 3: months across, one line per (profile, price); profile codes.
PRVG_XLSX_TRANSPOSED = build_xlsx(
    {
        "Grille tarifaire TTC": [
            [None, OCT, NOV],
            ["P011 - abonnement TTC (€/an)", 149.8, 152.46],
            ["P011 - prix moyen TTC (€/kWh)", 0.188, 0.19027],
            ["P012 - abonnement TTC (€/an)", 357.1, 360.79],
            ["P012 - prix moyen TTC (€/kWh)", 0.155, 0.1576],
        ]
    }
)

# Layout 2b: long table with a profile column and text months.
PRVG_XLSX_LONG = build_xlsx(
    {
        "Historique grilles": [
            ["Mois", "Profil", "Abonnement TTC (€/an)", "Prix moyen TTC (€/kWh)", "Fourchette basse TTC"],
            ["octobre 2026", "Cuisson / eau chaude", 149.8, 0.188, 0.1856],
            ["octobre 2026", "Chauffage", 357.1, 0.155, 0.14798],
            ["novembre 2026", "Cuisson / eau chaude", 152.46, 0.19027, 0.1876],
            ["novembre 2026", "Chauffage", 360.79, 0.1576, 0.14798],
        ]
    }
)

DEC = serial(_date(2026, 12, 1))

# Real CRE layout (checked against OPEN_DATA_GRDF.xlsx of 2026-11-28): history
# blocks dated in column A, unrounded values; next month's grid only on
# "Grilles CP", dated by the title of "Grille tarifaire TTC".
PRVG_XLSX_CRE = build_xlsx(
    {
        "Présentation": [[None, None, "Données relatives à la construction du prix repère de vente de gaz"]],
        "Coûts d'approvisionnement": [[None, OCT, 61.22], [None, NOV, 80.47]],
        "Grille tarifaire TTC": [
            [],
            [None, "Grilles tarifaires TTC prix repère au 1er décembre 2026"],
            [None, None, "Part fixe en €/an", "Part variable avec coûts d'approvisionnement (€/MWh)"],
            [None, "Consommateur type", None, "Minimale", "Moyenne", "Maximale"],
            [None, "Cuisson/eau chaude", 152.45959904534607, 196.87, 201.54587259118753, 211.27],
            [None, "Chauffage", 360.79159904534606, 159.34, 168.96090064498117, 187.75],
        ],
        "Grilles CP": [
            [],
            [None, "Grille publiée sur le site internet de la CRE"],
            [None, None, "Cuisson/eau chaude", None, "Chauffage"],
            [None, None, "HT", "TTC", "HT", "TTC"],
            [
                None,
                "Abonnement (€/an)",
                112.83966587112172,
                152.45959904534607,
                252.0396658711217,
                360.79159904534606,
            ],
            [None, "Part variable moyenne (€/kWh)", 0.15128999999999998, 0.20155, 0.12414, 0.16896],
            [None, "Part variable fourchette basse (€/kWh)", 0.1474, 0.19687000000000002, 0.11612, 0.15934],
        ],
        "Historique grilles": [
            [NOV, "Cuisson/eau chaude", None, "Chauffage"],
            [None, "HT", "TTC", "HT", "TTC"],
            [
                "Abonnement (€/an)",
                112.83966587112172,
                152.45959904534607,
                252.0396658711217,
                360.79159904534606,
            ],
            ["Part variable moyenne (€/kWh)", 0.1419, 0.19027000000000002, 0.11467000000000001, 0.1576],
            ["Part variable fourchette basse (€/kWh)", 0.138, 0.1856, 0.10665000000000001, 0.14798],
            ["Part variable fourchette haute (€/kWh)", 0.15, 0.19999, 0.13034, 0.17639],
            [],
            [OCT, "Cuisson/eau chaude", None, "Chauffage"],
            [None, "HT", "TTC", "HT", "TTC"],
            [
                "Abonnement (€/an)",
                112.83966587112172,
                152.45959904534607,
                252.0396658711217,
                360.79159904534606,
            ],
            ["Part variable moyenne (€/kWh)", 0.13194, 0.17832, 0.10464, 0.14557],
        ],
        "Historique PRVG moyen": [
            ["Date", "Prix repère moyen HT (€/MWh)", "Prix repère moyen TTC (€/MWh)"],
            [OCT, 131.18, 182.88],
            [NOV, 141.2, 194.9],
        ],
    }
)
