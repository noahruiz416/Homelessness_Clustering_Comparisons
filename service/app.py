"""Service usage cluster API: uvicorn service.app:app"""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Security
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .auth import require_api_key, warn_if_open
from .data import PHOENIX_RESOURCES, phoenix
from .train import ARTIFACT, LABELS, assign

MODEL = json.loads(ARTIFACT.read_text())
CACHE_SECONDS = 3600
RETRY_SECONDS = 60
DAYS_COVERED = 1826  # 2014 to 2018
ABOUT = """The clusters describe how much a person used services from 2014 to 2018. They do not
measure need, and they are not a ranking or a priority order.

One shelter bed night counts as much as one visit to any other service, so the clusters mostly
reflect shelter nights. In the 2014 - 2018 extract, everyone without a bed night is in Very Low
Use, whatever else they used."""


@asynccontextmanager
async def lifespan(_):
    warn_if_open()
    yield


app = FastAPI(
    title="Maricopa County service usage clusters",
    description=ABOUT,
    lifespan=lifespan,
    # Adds the Authorize button to the docs page. The middleware does the checking.
    dependencies=[Security(APIKeyHeader(name="X-API-Key", auto_error=False))],
)
app.middleware("http")(require_api_key)
_cache = {}
_retry_at = {}
_asking = {dataset: asyncio.Lock() for dataset in PHOENIX_RESOURCES}


@app.exception_handler(RequestValidationError)
async def invalid_request(_, error):
    """Leaves out the submitted values, which can be personal or, like NaN, not valid JSON."""
    return JSONResponse(
        {"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in error.errors()]}, 422)


class Usage(BaseModel):
    """How often one person used each service over about five years, like the extract.

    No name or ID is needed or accepted. A service that is left out counts as never used.
    """
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    ESNights: int = Field(0, ge=0, le=100000, description="Emergency shelter bed nights")
    ES: int = Field(0, ge=0, le=100000)
    TransitionalHousing: int = Field(0, ge=0, le=100000)
    PH: int = Field(0, ge=0, le=100000)
    StreetOutReach: int = Field(0, ge=0, le=100000)
    ServicesOnly: int = Field(0, ge=0, le=100000)
    Other: int = Field(0, ge=0, le=100000)
    SafeHaven: int = Field(0, ge=0, le=100000)
    PH_NoDis: int = Field(0, ge=0, le=100000, alias="PH-NoDis")
    HomelessPrev: int = Field(0, ge=0, le=100000)
    PHRapid: int = Field(0, ge=0, le=100000)
    CoordinatedAsses: int = Field(0, ge=0, le=100000)

    @model_validator(mode="after")
    def used_something(self):
        if not any(self.model_dump().values()):
            raise ValueError("At least one count must be above 0, because the clusters only "
                             "cover people who used a service")
        return self


class Prediction(BaseModel):
    total_usage: int = Field(description="bed_nights plus service_counts. Decides the cluster")
    bed_nights: int
    service_counts: int = Field(description="Every count except bed nights")
    cluster: Literal[tuple(LABELS)] = Field(description="Amount of service use, not of need")
    notes: list[str] = Field(description="Reasons to check the input. Usually empty")


@app.get("/health")
def health():
    return {"status": "ok", "trained_at": MODEL["trained_at"]}


@app.get("/model")
def model():
    """Totals above the first of the four `breaks` leave Very Low Use, and so on."""
    return MODEL | {"about": ABOUT}


@app.post("/predict")
def predict(usage: Usage) -> Prediction:
    total = sum(usage.model_dump().values())
    notes = []
    if bool(usage.ES) != bool(usage.ESNights):
        notes.append("Only one of ES and ESNights is above 0. In the extract they always occur "
                     "together, and a missing ESNights can change the cluster.")
    if usage.ESNights > DAYS_COVERED:
        notes.append(f"ESNights is more than the {DAYS_COVERED} days that the extract covers.")
    return Prediction(
        total_usage=total, bed_nights=usage.ESNights, service_counts=total - usage.ESNights,
        cluster=LABELS[int(assign(total, MODEL["breaks"]))], notes=notes)


@app.get("/live/phoenix/{dataset}")
async def live_phoenix(dataset: Literal["outcomes", "demographics", "exits"]):
    """Current City of Phoenix program totals. Context only; the model does not use them.

    Counts from 1 to 10 are null. When Phoenix is down, `stale` is true and `rows` holds the
    copy from `fetched_at`.
    """
    # One request at a time asks Phoenix. The others use the last copy, or wait for the first one
    # without holding a worker thread, so a slow Phoenix does not block the other routes.
    if dataset not in _cache or not _asking[dataset].locked():
        async with _asking[dataset]:
            await refresh(dataset)
    if dataset not in _cache:
        raise HTTPException(502, "Phoenix Open Data is unavailable")
    expires, copy = _cache[dataset]
    return {"source": "City of Phoenix Open Data", "dataset": dataset,
            "stale": time.monotonic() >= expires, **copy}


async def refresh(dataset):
    now = time.monotonic()
    expires, _ = _cache.get(dataset, (now, None))
    if now < max(expires, _retry_at.get(dataset, now)):
        return
    try:
        rows = await run_in_threadpool(phoenix, dataset)
    except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
        _retry_at[dataset] = now + RETRY_SECONDS
    else:
        _cache[dataset] = (now + CACHE_SECONDS, {
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": rows})
