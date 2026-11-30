"""ERC-8004 pilot, step 2: does the DApp success-modelling approach carry over to agents?

Same recipe as the DApp project, scaled down:
  unit            agent (agentId) instead of DApp
  launch          the Registered event
  activity        reputation feedback received (the only on-chain usage signal that exists
                  for every agent; payments to agentWallet are mostly on Base, not here)
  Sybil filter    "bulk raters" (clients that rated >= BULK_AGENTS agents, e.g. automated
                  liveness monitors) are separated from organic clients, the analogue of the
                  heavy-wallet filter in the DApp panel
  label           organic feedback in days 90-180 after registration (sustained use), plus
                  an alternative: >= 3 distinct organic clients by day 180
  features        first WINDOW days only (leakage-safe)
  evaluation      expanding folds by registration month, like the launch-year folds

  python erc8004_pilot/extract_events.py
  python erc8004_pilot/pilot_analysis.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

PKG = Path(__file__).resolve().parent
DATA = PKG / "data"
OUT = PKG / "results"
OUT.mkdir(exist_ok=True)
RPC = "https://rpc.mevblocker.io"
BULK_AGENTS = 50
WINDOW = 30            # feature window, days after registration
LABEL = (90, 180)      # label window, days after registration


def block_times(blocks: pd.Series) -> pd.Series:
    """Block -> timestamp by interpolating between two anchor blocks fetched once."""
    meta = json.loads((DATA / "extract_meta.json").read_text())
    anchors = {}
    for b in (meta["start_block"], meta["latest_block"]):
        r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getBlockByNumber",
                                     "params": [hex(b), False]}, timeout=60).json()
        anchors[b] = int(r["result"]["timestamp"], 16)
    (b0, t0), (b1, t1) = sorted(anchors.items())
    ts = t0 + (blocks - b0) * (t1 - t0) / (b1 - b0)
    return pd.to_datetime(ts, unit="s")


def gini(x):
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())) if n and x.sum() else np.nan


def scheme(uri):
    if not isinstance(uri, str) or not uri.strip():
        return "empty"
    u = uri.strip().lower()
    for p in ("ipfs://", "https://", "http://", "data:", "ar://"):
        if u.startswith(p):
            return p.rstrip(":/")
    return "other"


def main():
    reg = pd.read_csv(DATA / "registered.csv")
    fb = pd.read_csv(DATA / "feedback.csv")
    tr = pd.read_csv(DATA / "transfers.csv")
    uu = pd.read_csv(DATA / "uri_updates.csv")
    rs = pd.read_csv(DATA / "responses.csv")
    allb = pd.concat([reg["block"], fb["block"], tr["block"], uu["block"]])
    tmap = dict(zip(allb.unique(), block_times(pd.Series(allb.unique()))))
    for d in (reg, fb, tr, uu, rs):
        d["ts"] = d["block"].map(tmap) if len(d) else pd.NaT
    meta = json.loads((DATA / "extract_meta.json").read_text())
    now = max(tmap.values())
    reg = reg.sort_values("block").drop_duplicates("agentId")
    reg["month"] = reg["ts"].dt.to_period("M").astype(str)
    reg["scheme"] = reg["agentURI"].map(scheme)
    S = {"latest_block": meta["latest_block"], "data_through": str(now.date())}

    # ---------------- population ----------------
    S["n_agents"] = len(reg)
    own = reg.groupby("owner").size().sort_values(ascending=False)
    S["n_owners"] = len(own)
    S["owner_top10_share"] = float(own.head(10).sum() / len(reg))
    S["owner_gini"] = gini(own.values)
    S["owner_max_agents"] = int(own.iloc[0])
    S["share_registered_first_day"] = float((reg["ts"] < reg["ts"].min() + pd.Timedelta(days=1)).mean())
    S["uri_scheme_share"] = reg["scheme"].value_counts(normalize=True).round(4).to_dict()
    monthly = reg.groupby("month").size().rename("registrations").to_frame()

    # ---------------- feedback / Sybil screening ----------------
    S["n_feedback"] = len(fb)
    S["n_clients"] = fb["client"].nunique()
    S["agents_with_feedback_share"] = float(fb["agentId"].nunique() / len(reg))
    by_client = fb.groupby("client").agg(n=("agentId", "size"), agents=("agentId", "nunique"))
    by_client = by_client.sort_values("n", ascending=False)
    S["top_client_share"] = float(by_client["n"].iloc[0] / len(fb))
    S["top3_client_share"] = float(by_client["n"].head(3).sum() / len(fb))
    bulk = set(by_client.index[by_client["agents"] >= BULK_AGENTS])
    S["n_bulk_raters"] = len(bulk)
    S["bulk_feedback_share"] = float(fb["client"].isin(bulk).mean())
    owners = set(reg["owner"].str.lower())
    S["feedback_from_agent_owners_share"] = float(fb["client"].str.lower().isin(owners).mean())
    S["top_tags"] = fb["tag1"].fillna("").replace("", "(none)").value_counts().head(10).to_dict()
    fb["organic"] = ~fb["client"].isin(bulk)
    S["agents_with_organic_feedback_share"] = float(fb.loc[fb["organic"], "agentId"].nunique() / len(reg))
    monthly["feedback"] = fb.groupby(fb["ts"].dt.to_period("M").astype(str)).size()
    monthly["organic_feedback"] = fb[fb["organic"]].groupby(fb["ts"].dt.to_period("M").astype(str)).size()
    monthly = monthly.fillna(0).astype(int)
    monthly.to_csv(OUT / "monthly.csv")
    by_client.head(25).to_csv(OUT / "top_clients.csv")

    # ---------------- labels + leakage-safe features ----------------
    r = reg.set_index("agentId")
    fbj = fb.join(r[["ts"]].rename(columns={"ts": "reg_ts"}), on="agentId")
    fbj["age_d"] = (fbj["ts"] - fbj["reg_ts"]).dt.total_seconds() / 86400
    eligible = r[r["ts"] <= now - pd.Timedelta(days=LABEL[1])].copy()
    S["n_label_eligible"] = len(eligible)
    S["label_eligible_cohorts"] = sorted(eligible["month"].unique().tolist())

    org = fbj[fbj["organic"]]
    lab1 = org[(org["age_d"] >= LABEL[0]) & (org["age_d"] < LABEL[1])].groupby("agentId").size()
    lab2 = org[org["age_d"] < LABEL[1]].groupby("agentId")["client"].nunique()
    eligible["y_sustained"] = eligible.index.map(lambda a: int(lab1.get(a, 0) > 0))
    eligible["y_3clients"] = eligible.index.map(lambda a: int(lab2.get(a, 0) >= 3))
    S["base_rate_sustained"] = float(eligible["y_sustained"].mean())
    S["base_rate_3clients"] = float(eligible["y_3clients"].mean())
    S["n_pos_sustained"] = int(eligible["y_sustained"].sum())
    S["n_pos_3clients"] = int(eligible["y_3clients"].sum())

    w = fbj[fbj["age_d"] < WINDOW]
    feats = pd.DataFrame(index=eligible.index)
    feats["fb_n"] = w.groupby("agentId").size()
    feats["fb_organic_n"] = w[w["organic"]].groupby("agentId").size()
    feats["fb_clients"] = w.groupby("agentId")["client"].nunique()
    feats["fb_organic_clients"] = w[w["organic"]].groupby("agentId")["client"].nunique()
    feats["fb_bulk_n"] = w[~w["organic"]].groupby("agentId").size()
    feats["fb_value_mean"] = w.assign(v=w["value"] / 10.0 ** w["valueDecimals"]).groupby("agentId")["v"].mean()
    feats = feats.fillna({c: 0 for c in feats.columns if c != "fb_value_mean"})
    feats["has_uri"] = (eligible["scheme"] != "empty").astype(int)
    for s in ("ipfs", "https", "data"):
        feats[f"uri_{s}"] = (eligible["scheme"] == s).astype(int)
    uuj = uu.join(r[["ts"]].rename(columns={"ts": "reg_ts"}), on="agentId")
    uuj = uuj[(uuj["ts"] - uuj["reg_ts"]).dt.total_seconds() < WINDOW * 86400]
    feats["uri_updates"] = uuj.groupby("agentId").size().reindex(feats.index).fillna(0)
    # owner fleet size as of the end of the feature window (no future registrations)
    rr = reg[["agentId", "owner", "ts"]].sort_values("ts")
    fleet = []
    by_owner = {o: g["ts"].values for o, g in rr.groupby("owner")}
    for a, row in eligible.iterrows():
        t_end = np.datetime64(row["ts"] + pd.Timedelta(days=WINDOW))
        fleet.append(int((by_owner[row["owner"]] <= t_end).sum()))
    feats["log_owner_fleet"] = np.log1p(fleet)
    trj = tr[tr["from"] != "0x" + "0" * 40].join(r[["ts"]].rename(columns={"ts": "reg_ts"}), on="agentId")
    trj = trj[(trj["ts"] - trj["reg_ts"]).dt.total_seconds() < WINDOW * 86400]
    feats["transferred"] = (trj.groupby("agentId").size().reindex(feats.index).fillna(0) > 0).astype(int)
    feats["day1_cohort"] = (eligible["ts"] < reg["ts"].min() + pd.Timedelta(days=1)).astype(int)
    ds = feats.join(eligible[["month", "y_sustained", "y_3clients"]])
    ds.to_csv(OUT / "pilot_dataset.csv")

    # ---------------- expanding folds by registration month ----------------
    months = sorted(ds["month"].unique())
    rows = []
    X = [c for c in feats.columns]
    for target in ("y_sustained", "y_3clients"):
        oof = []
        for m in months[1:]:
            trn, val = ds[ds["month"] < m], ds[ds["month"] == m]
            if trn[target].nunique() < 2 or val[target].nunique() < 2:
                continue
            Xt, Xv = trn[X].fillna(0), val[X].fillna(0)
            lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=2000,
                                                                    class_weight="balanced"))
            hgb = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05,
                                                 class_weight="balanced", random_state=0)
            lr.fit(Xt, trn[target])
            hgb.fit(Xt, trn[target])
            oof.append(pd.DataFrame({"month": m, "y": val[target].values,
                                     "lr": lr.predict_proba(Xv)[:, 1], "hgb": hgb.predict_proba(Xv)[:, 1],
                                     "base": val["fb_organic_n"].values + 0.01 * val["fb_n"].values}))
        if not oof:
            continue
        o = pd.concat(oof)
        for mdl in ("base", "lr", "hgb"):
            rows.append({"target": target, "model": mdl, "n": len(o), "n_pos": int(o["y"].sum()),
                         "val_months": ",".join(sorted(o["month"].unique())),
                         "auc": roc_auc_score(o["y"], o[mdl]), "pr_auc": average_precision_score(o["y"], o[mdl]),
                         "base_rate": o["y"].mean()})
    ev = pd.DataFrame(rows)
    ev.to_csv(OUT / "pilot_model_eval.csv", index=False)
    S["model_eval"] = ev.round(4).to_dict(orient="records")
    (OUT / "summary.json").write_text(json.dumps(S, indent=2, default=str))

    pd.set_option("display.width", 200)
    print(json.dumps({k: v for k, v in S.items() if k != "model_eval"}, indent=2, default=str))
    print("\nmonthly:\n" + monthly.to_string())
    print("\ntop clients:\n" + by_client.head(8).to_string())
    print("\nmodel eval:\n" + ev.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
