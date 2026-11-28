"""Constants for the Prix Énergie FR integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "prix_energie"
MANUFACTURER: Final = "Open data CRE / data.gouv.fr"

UPDATE_INTERVAL: Final = timedelta(hours=6)
STORAGE_VERSION: Final = 1

# --- Sources -----------------------------------------------------------------
# Dataset "Historique des tarifs réglementés de vente d'électricité pour les
# consommateurs résidentiels" (CRE) on data.gouv.fr. Resources are discovered
# through the data.gouv.fr API so a re-upload (new resource id) does not break
# the integration.
TRVE_DATASET_API: Final = (
    "https://www.data.gouv.fr/api/1/datasets/"
    "historique-des-tarifs-reglementes-de-vente-delectricite-pour-les-consommateurs-residentiels/"
)
# Last-resort direct link to the "Option Base" CSV (known resource id).
TRVE_BASE_FALLBACK_CSV: Final = "https://www.data.gouv.fr/fr/datasets/r/c13d05e5-9e55-4d03-bf7e-042a2ade7e49"
# Monthly gas reference price (prix repère de vente de gaz naturel, GRDF zone):
# CRE open data workbook (fixed URL, updated every month, made for machines),
# with the web page as a fallback.
PRVG_OPEN_DATA_XLSX: Final = (
    "https://www.cre.fr/fileadmin/Documents/Open_data/Marches_de_detail/OPEN_DATA_GRDF.xlsx"
)
PRVG_PAGE: Final = (
    "https://www.cre.fr/consommateurs/prix-reperes-et-references/"
    "prix-repere-de-vente-de-gaz-naturel-a-destination-des-clients-residentiels.html"
)

# Water prices: dataset built every Saturday from the SISPEA open data by the
# repository workflow (.github/workflows/water-prices.yml), read on Sunday evening.
WATER_DATA_URL: Final = "https://raw.githubusercontent.com/globoudou/home-assistant-prix-energie/water-data"
WATER_REFRESH_WEEKDAY: Final = 6  # Sunday
WATER_REFRESH_HOUR: Final = 20
WATER_REFRESH_MINUTE: Final = 17
WATER_MAX_AGE: Final = timedelta(days=8)  # missed Sunday (instance off): fetch anyway
WATER_STALE_AGE: Final = timedelta(days=21)  # dataset not rebuilt for 3 weeks
# Commune search (API Découpage administratif, Etalab).
GEO_API_URL: Final = "https://geo.api.gouv.fr"

# --- Config keys -------------------------------------------------------------
CONF_ENERGIES: Final = "energies"
ENERGY_ELEC: Final = "electricity"
ENERGY_GAS: Final = "gas"
ENERGY_WATER: Final = "water"

# Electricity
CONF_ELEC_OPTION: Final = "elec_option"
OPTION_BASE: Final = "base"
OPTION_HPHC: Final = "hphc"
CONF_ELEC_POWER: Final = "elec_power_kva"
CONF_ELEC_SOURCE: Final = "elec_source"
CONF_ELEC_SUBSCRIPTION: Final = "elec_custom_subscription"
CONF_ELEC_PRICE_BASE: Final = "elec_custom_base"
CONF_ELEC_PRICE_HP: Final = "elec_custom_hp"
CONF_ELEC_PRICE_HC: Final = "elec_custom_hc"
CONF_HC_SCHEDULE: Final = "hc_schedule"
CONF_HC_ENTITY: Final = "hc_entity"

# Gas
CONF_GAS_PROFILE: Final = "gas_profile"
GAS_COOKING: Final = "cooking"
GAS_HEATING: Final = "heating"
CONF_GAS_SOURCE: Final = "gas_source"
CONF_GAS_SUBSCRIPTION: Final = "gas_custom_subscription"
CONF_GAS_PRICE: Final = "gas_custom_kwh"
CONF_GAS_COEF: Final = "gas_kwh_per_m3"

# Water
CONF_WATER_PRICE: Final = "water_price_m3"
CONF_WATER_SUBSCRIPTION: Final = "water_subscription"
CONF_WATER_SOURCE: Final = "water_source"
CONF_WATER_SEARCH: Final = "water_search"
CONF_WATER_SEWERAGE: Final = "water_sewerage"
CONF_WATER_AREA: Final = "water_area"  # commune:<insee> | department:<code> | region:<code>
CONF_WATER_AREA_NAME: Final = "water_area_name"
CONF_WATER_DEPARTMENT: Final = "water_department"
CONF_WATER_REGION: Final = "water_region"
AREA_COMMUNE: Final = "commune"
AREA_DEPARTMENT: Final = "department"
AREA_REGION: Final = "region"
AREA_NATIONAL: Final = "national"

SOURCE_REGULATED: Final = "regulated"  # TRVE (elec) / PRVG (gas)
SOURCE_CUSTOM: Final = "custom"

GAS_DATA_OPEN_DATA: Final = "open_data"
GAS_DATA_WEB_PAGE: Final = "web_page"

POWERS_KVA: Final = [3, 6, 9, 12, 15, 18, 24, 30, 36]

DEFAULT_HC_SCHEDULE: Final = "22:00-06:00"
DEFAULT_GAS_COEF: Final = 11.2
