"""Agent APIs: the ERC-8004 success study (erc8004_success/).

Served from dashboard/backend/agent_data/agents.json, written by demo/script/build_agents.py from the
pipeline's results (the raw chain data is git-ignored, so this copy ships with the app):
  meta, funnel, flags, tiers     the sample, the registration-to-use funnel and the fake-use filters
  successes, cohorts             agents with sustained use, and success by registration month
  drivers, eval, boot, importance, external   traits of successful agents and the day-30 model's scores
  watch                          recent agents scored by the model (outcome not known yet)

The API serves this file; it does not re-collect or re-score anything.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

DATA = Path(os.environ.get("AGENT_DATA", Path(__file__).resolve().parent / "agent_data"))
router = APIRouter(prefix="/api/agents", tags=["agents (ERC-8004)"])

SUCCESS_COLS = ["chain", "agent_id", "name", "reg_month", "early_users", "label_users", "label_payers",
                "label_reviewers", "label_usd", "answers_today", "tier"]
WATCH_COLS = ["chain", "agent_id", "name", "reg_month", "declares_service", "early_users", "answers_today", "p_still_used"]


@lru_cache(maxsize=1)
def _data() -> dict:
    path = DATA / "agents.json"
    if not path.exists():
        raise HTTPException(503, "agent data missing: agents.json (run demo/script/build_agents.py)")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/summary")
def agents_summary():
    """The sample, the funnel per chain, fake-use filter shares, success tiers and x402 payment totals."""
    d = _data()
    return {k: d[k] for k in ("meta", "funnel", "flags", "tiers", "payments", "cohorts")} | {
        "notes": ("Success = at least 3 distinct genuine users (Sybil-screened reviewers plus x402 payers) in days "
                  "90-179 after registration, and at least 25% of the early rate. Tiers: 0 dead, 1 alive, 2 used, "
                  "3 sustained, 4 breakout. Copies of one agent are merged first.")}


@router.get("/successes")
def agents_successes(
    chain: str | None = Query(None, description="base or eth", examples=["base"]),
    tier: int | None = Query(None, ge=3, le=4, description="3 = sustained, 4 = breakout", examples=[4]),
):
    """Agents with sustained use (tier 3) or breakout use (tier 4), most users first."""
    rows = [dict(zip(SUCCESS_COLS, r)) for r in _data()["successes"]]
    if chain:
        rows = [r for r in rows if r["chain"] == chain.lower()]
    if tier is not None:
        rows = [r for r in rows if r["tier"] == tier]
    return {"n": len(rows), "rows": rows}


@router.get("/model")
def agents_model():
    """Day-30 model scores on unseen registration months, the bootstrap vs the Szabo-Huberman baseline,
    traits of successful agents, permutation importance and the 8004scan comparison."""
    d = _data()
    return {"target": "still used in days 90-179 (y_retained)", "sample": d["eval_n"],
            "eval": [dict(zip(["label", "model", "roc_auc", "pr_auc", "precision_at_k"], r)) for r in d["eval"]],
            "bootstrap_vs_szabo": [dict(zip(["label", "d_pr_auc", "lo", "hi", "p_better"], r)) for r in d["boot"]],
            "drivers": [dict(zip(["trait", "lift", "rate_with", "rate_without", "n_with", "share_of_successes"], r))
                        for r in d["drivers"]],
            "importance": [dict(zip(["signal", "importance"], r)) for r in d["importance"]],
            "external_8004scan": d["external"]}


@router.get("/watchlist")
def agents_watchlist(limit: int = Query(25, ge=1, le=25)):
    """Agents registered too recently to judge, ranked by the model's chance they are still used in days 90-179."""
    rows = [dict(zip(WATCH_COLS, r)) for r in _data()["watch"]][:limit]
    return {"n": len(rows), "rows": rows}
