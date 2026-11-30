"""Build demo/site/data_agents.js: the data behind the Agents (ERC-8004) page. Run from the
repo root, after the ERC-8004 pipeline (python erc8004_success/run_all.py --from build):

    python demo/script/build_agents.py

Sources (erc8004_success/results/, plus two git-ignored files when present):
  summary.json, funnel.csv, drivers.csv, model_eval.csv, model_bootstrap.csv,
  permutation_importance.csv, predictions_young.csv, external_8004scan.json
  agents_all.csv                  every agent with its labels (local only; needed for the success list)
  ../data/base/payments.csv       inbound USDC transfers to agent wallets (local only)

Also writes dashboard/backend/agent_data/agents.json for /api/agents/*, so the deploy is self-contained.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "erc8004_success" / "results"
DATA = ROOT / "erc8004_success" / "data"
OUT = ROOT / "demo" / "site" / "data_agents.js"
API_OUT = ROOT / "dashboard" / "backend" / "agent_data"

FEATURE_LABEL = {
    "log_early_usd": "USD paid to it in the first 30 days",
    "early_payers": "Paying users in the first 30 days",
    "early_cp": "Genuine users in the first 30 days",
    "early_fb_clients": "Genuine reviewers in the first 30 days",
    "has_oasf": "Declares an OASF skill list",
    "uri_ipfs": "Registration file on IPFS",
    "has_mcp": "Declares an MCP server",
    "has_ens": "Declares an ENS name",
    "has_a2a": "Declares an A2A agent card",
    "uri_updates_w": "Updated its file in the first 30 days",
    "has_web": "Declares a website",
    "n_trust": "Trust models declared",
    "multi_chain": "Registered on more than one chain",
    "n_services": "Services declared",
    "deployed": "Declares at least one service",
    "has_image": "Has an image",
    "self_ref": "File points back to its own on-chain ID",
    "x402": "Advertises x402 payments",
    "day1": "Registered in the first week of the registry",
    "log_owner_fleet": "Size of the owner's fleet",
    "log_operator_agents": "Agents run by the same operator",
    "is_base": "On Base (vs Ethereum)",
    "has_uri": "Has a registration file",
    "log_desc_len": "Length of its description",
    "log_copies_asof": "Copies of it registered",
    "log_batch_size": "Agents minted in the same transaction",
    "log_cohort_regs": "Registrations the same day",
    "operator_prior_used": "Operator already had a used agent",
    "first_cp_day": "Day of its first genuine user",
    "log_fb_all_w": "All feedback in the first 30 days (unscreened)",
    "log_fb_bulk_w": "Feedback from bulk raters",
    "fb_pos_share_w": "Share of positive feedback",
    "uri_https": "Registration file on HTTPS",
    "uri_data": "Registration file inline (data: URI)",
    "json_ok": "Registration file is valid JSON",
    "asof_exact": "File version is exact for day 30",
    "metadata_sets_w": "Metadata updates in the first 30 days",
    "wallet_set_w": "Set an agent wallet in the first 30 days",
    "transferred_w": "Changed owner in the first 30 days",
    "responses_w": "Replied to feedback in the first 30 days",
    "val_requests_w": "Validation requests in the first 30 days",
    "file_imputed": "File copied from a sibling on the same host",
}
MODEL_LABEL = {
    "persistence": "Persistence (early users)",
    "szabo": "Szabo–Huberman (log early users)",
    "readiness_lr": "Registration file only",
    "lr": "Logistic, all signals",
    "hgb": "Boosted trees",
    "hgb_soft": "Boosted trees, soft labels",
}


def r(x, d=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def s(x):
    return x if isinstance(x, str) and x.strip() else None


summary = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
out = {"meta": {k: summary[k] for k in ("data_end", "window_days", "label_days", "n_agents", "n_owners",
                                        "n_operators", "n_representatives", "n_feedback", "feedback_genuine_share",
                                        "n_eligible_reps", "eligible_cohorts", "n_pos", "base_rates")},
       "flags": summary["feedback_flag_share"],
       "tiers": {str(int(float(k))): v for k, v in summary["tiers"].items()}}

fn = pd.read_csv(RES / "funnel.csv")
out["funnel"] = {c: [[x.stage, int(x.agents), int(x.representatives), int(x.operators)] for x in g.itertuples()]
                 for c, g in fn.groupby("chain")}

dr = pd.read_csv(RES / "drivers.csv").sort_values("lift", ascending=False)
dr = dr[dr["feature"] != "early_payers"]  # same split as log_early_usd
out["drivers"] = [[FEATURE_LABEL.get(x.feature, x.feature), r(x.lift, 2), r(x.rate_with, 4), r(x.rate_without, 4),
                   int(x.n_with), r(x.share_of_successes_with, 3)] for x in dr.head(12).itertuples()]

ev = pd.read_csv(RES / "model_eval.csv")
out["eval"] = [[MODEL_LABEL.get(x.model, x.model), x.model, r(x.roc_auc, 3), r(x.pr_auc_target, 4), r(x.precision_at_k, 3)]
               for x in ev.itertuples()]
out["eval_n"] = {"n": int(ev.n.iloc[0]), "pos": int(ev.n_pos.iloc[0]), "base": r(ev.base_rate.iloc[0], 4)}
bs = pd.read_csv(RES / "model_bootstrap.csv")
out["boot"] = [[MODEL_LABEL.get(x.model, x.model), r(x.d_target_ap, 4), r(x.t_lo, 4), r(x.t_hi, 4), r(x.p_better_target, 3)]
               for x in bs.itertuples()]
pi = pd.read_csv(RES / "permutation_importance.csv").sort_values("importance", ascending=False)
out["importance"] = [[FEATURE_LABEL.get(x.feature, x.feature), r(x.importance, 4)] for x in pi.head(10).itertuples()]
ext = RES / "external_8004scan.json"
out["external"] = json.loads(ext.read_text(encoding="utf-8")) if ext.exists() else None

yg = pd.read_csv(RES / "predictions_young.csv")
out["watch"] = [[x.chain, int(x.agentId), s(x.name), x.reg_month, int(x.deployed == 1), r(x.early_cp, 0),
                 int(x.alive_now == 1), r(x.p_success, 3)] for x in yg.head(25).itertuples()]

# the success list and cohort table need the full agent table (git-ignored); keep the last build's copy otherwise
prev = json.loads((API_OUT / "agents.json").read_text(encoding="utf-8")) if (API_OUT / "agents.json").exists() else {}
ag_path = RES / "agents_all.csv"
if ag_path.exists():
    ag = pd.read_csv(ag_path, low_memory=False)
    el = ag[(ag["eligible"] == 1) & (ag["is_rep"] == 1)]
    top = el[el["y_tier"] >= 3].sort_values(["y_tier", "label_cp"], ascending=False)
    out["successes"] = [[x.chain, int(x.agentId), s(x.name), x.reg_month, r(x.early_cp, 0), r(x.label_cp, 0),
                         r(x.label_payers, 0), r(x.label_fb_clients, 0), r(x.label_usd, 2), int(x.alive_now == 1),
                         int(x.y_tier)] for x in top.itertuples()]
    co = el.groupby("reg_month").agg(n=("agentId", "size"), deployed=("deployed", "sum"),
                                     retained=("y_retained", "sum"), sustained=("y_sustained", "sum"))
    out["cohorts"] = [[m, int(x.n), int(x.deployed), int(x.retained), int(x.sustained)] for m, x in co.iterrows()]
else:
    out["successes"], out["cohorts"] = prev.get("successes", []), prev.get("cohorts", [])

pay_path = DATA / "base" / "payments.csv"
if pay_path.exists():
    p = pd.read_csv(pay_path)
    v = p[p["x402"] == 1]
    out["payments"] = {"transfers": int(len(p)), "x402_transfers": int(len(v)), "x402_usd": r(v["usd"].sum(), 0),
                       "wallets_paid": int(v["wallet"].nunique()), "payers": int(v["payer"].nunique())}
else:
    out["payments"] = prev.get("payments")

API_OUT.mkdir(parents=True, exist_ok=True)
(API_OUT / "agents.json").write_text(json.dumps(out, indent=1, allow_nan=False), encoding="utf-8")
OUT.write_text("window.AGENTS=" + json.dumps(out, separators=(",", ":"), allow_nan=False) + ";\n", encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size/1e3:.0f} KB): {len(out['successes'])} successful agents, "
      f"{len(out['watch'])} on the watchlist, {len(out['cohorts'])} cohorts")
