"""Data for the usage clusters and the live Phoenix figures.

The clusters need one row per person, which only an HMIS extract has. No public
feed has that, so HMIS_EXTRACT can point training at a newer extract. Phoenix
publishes live totals per program. Those give context and never train the model.
"""
import os
from pathlib import Path

import httpx
import pandas as pd

DEFAULT_EXTRACT = Path(__file__).parents[1] / "Data" / "HMIS Data Extract.csv"
# Extract column -> name used in the project, from Production_Files/ETL.py
SERVICES = {
    "projecttype_1_bednights": "ESNights",
    "projecttype_1_count": "ES",
    "projecttype_2_count": "TransitionalHousing",
    "projecttype_3_count": "PH",
    "projecttype_4_count": "StreetOutReach",
    "projecttype_6_count": "ServicesOnly",
    "projecttype_7_count": "Other",
    "projecttype_8_count": "SafeHaven",
    "projecttype_10_count": "PH-NoDis",
    "projecttype_12_count": "HomelessPrev",
    "projecttype_13_count": "PHRapid",
    "projecttype_14_count": "CoordinatedAsses",
}

PHOENIX_API = "https://www.phoenixopendata.com/api/3/action/datastore_search"
PHOENIX_RESOURCES = {
    "outcomes": "33d86336-207c-44b6-878e-331f256f4785",
    "demographics": "e34df036-352a-4e59-99b8-31784cd20b85",
    "exits": "7499da1a-8f6f-4777-b271-e298cbfe4d4f",
}
# Groups smaller than this are not published.
MIN_PEOPLE = 11


def extract_source():
    return os.environ.get("HMIS_EXTRACT") or str(DEFAULT_EXTRACT)


def total_usage(source):
    """Each person's bed nights plus service counts. Blank means never used."""
    extract = pd.read_csv(source)
    missing = set(SERVICES) - set(extract.columns)
    if missing:
        raise ValueError(f"The extract is missing columns: {sorted(missing)}")
    return extract[list(SERVICES)].fillna(0).sum(axis=1)


def withhold_small_counts(row):
    figures = {k for k, v in row.items() if isinstance(v, (int, float))}
    # Lengths of stay are days, not people.
    small = {k for k in figures if 0 < row[k] < MIN_PEOPLE and not k.endswith("_LOS")}
    if "COUNT_CLIENTS_UNIQUE_ID" in small:
        small = figures
    return {k: None if k in small else v for k, v in row.items()}


def phoenix(dataset):
    response = httpx.get(
        PHOENIX_API, params={"resource_id": PHOENIX_RESOURCES[dataset], "limit": 5000}, timeout=30)
    response.raise_for_status()
    result = response.json()["result"]
    return [withhold_small_counts({k: v for k, v in row.items() if k != "_id"})
            for row in result["records"]]
