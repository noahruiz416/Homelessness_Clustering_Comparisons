"""Service usage cluster API: uvicorn service.app:app"""
import json
import time
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from .auth import require_api_key, warn_if_open
from .data import phoenix
from .train import ARTIFACT, LABELS, assign

MODEL = json.loads(ARTIFACT.read_text())
CACHE_SECONDS = 3600


@asynccontextmanager
async def lifespan(_):
    warn_if_open()
    yield


app = FastAPI(
    title="Maricopa County service usage clusters",
    lifespan=lifespan,
    # Adds the Authorize button to the docs page. The middleware does the checking.
    dependencies=[Security(APIKeyHeader(name="X-API-Key", auto_error=False))],
)
app.middleware("http")(require_api_key)
_cache = {}


@app.exception_handler(RequestValidationError)
async def invalid_request(_, error):
    """Leaves out the submitted values, which can be personal or, like NaN, not valid JSON."""
    return JSONResponse(
        {"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in error.errors()]}, 422)


class Usage(BaseModel):
    """How often one person used each service. No name or ID is needed or accepted."""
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


@app.get("/health")
def health():
    return {"status": "ok", "trained_at": MODEL["trained_at"]}


@app.get("/model")
def model():
    return MODEL


@app.post("/predict")
def predict(usage: Usage):
    total = sum(usage.model_dump().values())
    return {"total_usage": total, "cluster": LABELS[int(assign(total, MODEL["breaks"]))]}


@app.get("/live/phoenix/{dataset}")
def live_phoenix(dataset: Literal["outcomes", "demographics", "exits"]):
    """Current City of Phoenix program totals. Context only; the model does not use them."""
    fetched, rows = _cache.get(dataset, (None, None))
    if fetched is None or time.monotonic() - fetched > CACHE_SECONDS:
        try:
            rows = phoenix(dataset)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise HTTPException(502, "Phoenix Open Data is unavailable") from error
        _cache[dataset] = (time.monotonic(), rows)
    return {"source": "City of Phoenix Open Data", "dataset": dataset, "rows": rows}
