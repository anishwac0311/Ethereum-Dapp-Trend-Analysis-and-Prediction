"""Step 7 (optional check): does our success label agree with 8004scan's leaderboard?

8004scan scores every agent (v5 policy: service health 25%, engagement 30%, publisher 20%,
compliance 15%, momentum 10%). Its score is today's, so it is only an outside reference for
our post-window label, never a feature. We fetch it for every eligible representative with
a genuine counterparty plus a random sample of the rest, then report how well the 8004scan
score ranks our successes (AUC) and its rank correlation with label-window counterparties.

  python erc8004_success/external_8004scan.py --sample 400
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

from common import UA, out_dir
from config import CHAINS

API = "https://www.8004scan.io/api/v1/public/agents/{chain_id}/{agent_id}"


def fetch(chain_id: int, agent_id: int) -> dict:
    for i in range(4):
        try:
            r = requests.get(API.format(chain_id=chain_id, agent_id=agent_id), headers=UA, timeout=30)
            if r.status_code == 429:
                time.sleep(5 * (i + 1))
                continue
            if r.status_code != 200:
                return {"scan_status": f"http_{r.status_code}"}
            d = r.json().get("data") or {}
            return {"scan_status": "ok", "scan_total_score": d.get("total_score"),
                    "scan_health_score": d.get("health_score"), "scan_rank": d.get("rank"),
                    "scan_feedbacks": d.get("total_feedbacks"), "scan_avg_score": d.get("average_score"),
                    "scan_endpoint_verified": d.get("is_endpoint_verified"),
                    "scan_x402": d.get("x402_supported"), "scan_active": d.get("is_active")}
        except (requests.RequestException, ValueError):
            time.sleep(3 * (i + 1))
    return {"scan_status": "error"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=400, help="random agents without counterparties")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    out = out_dir()
    ds = pd.read_csv(out / "dataset.csv", low_memory=False)
    pick = pd.concat([ds[ds["label_cp"] > 0],
                      ds[ds["label_cp"] == 0].sample(min(args.sample, int((ds["label_cp"] == 0).sum())), random_state=0)])
    ids = [(CHAINS[c]["chain_id"], int(a)) for c, a in zip(pick["chain"], pick["agentId"])]
    print(f"fetching {len(ids)} agents from 8004scan")
    with ThreadPoolExecutor(args.workers) as ex:
        res = list(ex.map(lambda x: fetch(*x), ids))
    sc = pd.concat([pick.reset_index(drop=True), pd.DataFrame(res)], axis=1)
    sc.to_csv(out / "external_8004scan.csv", index=False)
    ok = sc[sc["scan_status"] == "ok"].copy()
    ok["scan_total_score"] = pd.to_numeric(ok["scan_total_score"], errors="coerce")
    # undo the case-control sampling so the AUC and rates describe the eligible population
    n0 = int((ds["label_cp"] == 0).sum())
    w = np.where(ok["label_cp"] > 0, 1.0, n0 / max(int((ok["label_cp"] == 0).sum()), 1))
    res = {"n_fetched": len(ok)}
    for y in ["y_sustained", "y_sustained_alive", "y_retained"]:
        if ok[y].nunique() == 2:
            res[f"auc_8004scan_score_for_{y}"] = roc_auc_score(ok[y], ok["scan_total_score"].fillna(0), sample_weight=w)
    res["spearman_score_vs_label_cp"] = spearmanr(ok["scan_total_score"], ok["label_cp"], nan_policy="omit").statistic
    hi = ok["scan_total_score"] >= ok["scan_total_score"].quantile(0.9)
    for y in ["y_sustained", "y_retained"]:
        res[f"{y}_rate_in_8004scan_top_decile"] = float(np.average(ok.loc[hi, y], weights=w[hi.values]))
        res[f"{y}_rate_elsewhere"] = float(np.average(ok.loc[~hi, y], weights=w[~hi.values]))
    (out / "external_8004scan.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
