"""Model APIs: the v3 success model's predictions and scores.

Served from dashboard/backend/model_data/, written by demo/script/build_more.py from the
modelling pipeline's outputs (model/tables/ is git-ignored, so these copies ship with the app):
  predictions.csv     honest out-of-fold predictions for 2021–2024 launches, with the real outcome
  forecast_2025.csv   production-model scores for 2025 launches (outcome not known yet)
  summary.json        metrics, confidence bands, two-stage policy, modelling journey, ensemble members

The API serves these files; it does not retrain or re-score anything.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Path as PathParam, Query

DATA = Path(os.environ.get("MODEL_DATA", Path(__file__).resolve().parent / "model_data"))
router = APIRouter(prefix="/api", tags=["model"])


def _records(df: pd.DataFrame) -> list[dict]:
    out = df.to_dict(orient="records")
    for r in out:
        for k, v in r.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                r[k] = None
    return out


@lru_cache(maxsize=None)
def _csv(name: str) -> pd.DataFrame:
    path = DATA / name
    if not path.exists():
        raise HTTPException(503, f"model data missing: {name} (run demo/script/build_more.py)")
    return pd.read_csv(path)


@router.get("/health")
def health():
    """Liveness check for load balancers and ECS."""
    return {"status": "ok", "model_data": (DATA / "predictions.csv").exists()}


@router.get("/model/summary")
def model_summary():
    """Scores at month 3 and month 6, confidence bands, the two-stage policy, the modelling journey and ensemble members."""
    path = DATA / "summary.json"
    if not path.exists():
        raise HTTPException(503, "model data missing: summary.json")
    s = json.loads(path.read_text(encoding="utf-8"))
    s["notes"] = ("Scores are pooled out-of-fold over launch years 2021–2024: each year is predicted by a model trained only "
                  "on earlier years. Success = mean wallets in months 10–12 >= 1,000 and >= 25% of the peak in the first "
                  "three months. Bands: p < thr[0] likely fail, p >= thr[1] likely success, otherwise unsure.")
    return s


@router.get("/model/predictions")
def model_predictions(
    test_year: int | None = Query(None, description="Launch year, 2021–2024", examples=[2024]),
    category: str | None = Query(None, description="DEX, DeFi, Infrastructure, NFT, Gaming, Social or Other", examples=["DeFi"]),
    band: str | None = Query(None, description="Month-3 band: success, unsure or fail", examples=["success"]),
    success: int | None = Query(None, description="1 = was a success, 0 = was not"),
    limit: int = Query(500, ge=1, le=1000),
):
    """Honest out-of-fold predictions (p3 = month 3, p6 = month 6) for DApps launched 2021–2024, with the outcome."""
    df = _csv("predictions.csv")
    if test_year is not None:
        df = df[df.test_year == test_year]
    if category:
        df = df[df.category.str.lower() == category.lower()]
    if band:
        df = df[df.band3 == band]
    if success is not None:
        df = df[df.success == success]
    return {"n": int(len(df)), "rows": _records(df.head(limit))}


@router.get("/model/forecast")
def model_forecast(limit: int = Query(200, ge=1, le=1000)):
    """2025 launches scored by the production model, highest month-3 chance first. Outcomes are not known yet."""
    f = _csv("forecast_2025.csv").sort_values("p3", ascending=False)
    return {"n": int(len(f)), "rows": _records(f.head(limit))}


@router.get("/model/dapp/{slug}")
def model_dapp(slug: str = PathParam(..., description="DApp slug, e.g. 1inch-swap (out of fold) or ekubo (2025 forecast). Find slugs in /api/model/predictions.", examples=["1inch-swap"])):
    """The model's calls for one DApp: out-of-fold with its outcome, or a 2025 forecast."""
    for name, kind in (("predictions.csv", "out_of_fold"), ("forecast_2025.csv", "forecast_2025")):
        df = _csv(name)
        hit = df[df.slug == slug]
        if len(hit):
            return {"kind": kind, **_records(hit)[0]}
    raise HTTPException(404, f"no model call for slug '{slug}'. Use a real slug from /api/model/predictions or /api/model/forecast (for example 1inch-swap or ekubo). The model scores launches from 2021 on with 3+ months of data.")
