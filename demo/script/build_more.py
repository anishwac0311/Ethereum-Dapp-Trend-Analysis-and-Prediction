"""Build demo/site/data_more.js: the data behind Explore, the model page and the
"You vs the model" game. Run from the repo root, after build_data.py:

    python demo/script/build_more.py

Sources (all already in the repo):
  dapp_data_v2/*.csv                     DApp directory, monthly series, category totals
  model/tables/iterations_oof_k{3,6}.csv honest out-of-fold predictions (v3 nested ensemble)
  model/tables/dataset_k{3,6}.csv        the early signals the model reads
  model/tables/final_*.csv, iterations_k{3,6}.csv   metrics, bands, two-stage policy, every model tried
  dashboard/backend/dictionary.py        table and column descriptions

Also writes dashboard/backend/model_data/ (predictions.csv, forecast_2025.csv, summary.json) for /api/model/*.
model/tables/ is git-ignored, so these copies are what the deployed backend serves.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "dapp_data_v2"
MT = ROOT / "model" / "tables"
OUT = ROOT / "demo" / "site" / "data_more.js"
API_OUT = ROOT / "dashboard" / "backend" / "model_data"
sys.path.insert(0, str(ROOT / "dashboard" / "backend"))
import dictionary as DICT  # noqa: E402

EPS = 1e-4


def r(x, d=4):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def logit(p):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def lofo_platt(oof, z, y):
    """Same calibration as model/final_model.py: leave-one-fold-out Platt scaling."""
    p = np.full(len(oof), np.nan)
    for f in oof["fold"].unique():
        m = (oof["fold"] == f).values
        cal = LogisticRegression().fit(z[~m].reshape(-1, 1), y[~m])
        p[m] = cal.predict_proba(z[m].reshape(-1, 1))[:, 1]
    return p


def band(p, lo, hi):
    return "fail" if p < lo else "success" if p >= hi else "unsure"


static = pd.read_csv(V2 / "dapp_static.csv")
life = pd.read_csv(V2 / "dapp_lifecycle.csv")
names = dict(zip(static.slug, static.name)) | dict(zip(life.slug, life.name))
cats = dict(zip(static.slug, static.category_group)) | dict(zip(life.slug, life.category_group))

panel = pd.read_csv(V2 / "dapp_panel.csv", usecols=["slug", "month", "active_wallets", "tx_count", "gas_used"])
panel["month"] = panel["month"].str[:7]
panel = panel.sort_values(["slug", "month"])
mi = lambda s: int(s[:4]) * 12 + int(s[5:7]) - 1
ALL_MONTHS = sorted(panel.month.unique())
M0 = ALL_MONTHS[0]
series = {}
for slug, g in panel.groupby("slug"):
    g = g[g.active_wallets.fillna(0) > 0]
    if g.empty:
        continue
    start = g.month.iloc[0]
    full = panel[(panel.slug == slug) & (panel.month >= start)]
    series[slug] = {
        "start": mi(start) - mi(M0),
        "w": [int(v) if np.isfinite(v) else 0 for v in full.active_wallets.fillna(0)],
        "tx": [int(v) if np.isfinite(v) else 0 for v in full.tx_count.fillna(0)],
    }

# ---------- model: honest out-of-fold predictions ----------
model = {}
oofs, thr = {}, {}
for k in (3, 6):
    oof = pd.read_csv(MT / f"iterations_oof_k{k}.csv")
    y = oof["y_sustained_12"].values
    oof["p"] = lofo_platt(oof, logit(oof["ens_nested"].values), y)
    b = pd.read_csv(MT / f"final_bands_k{k}.csv").set_index("split")
    lo, hi = b.loc["chosen_on_2021_2023", ["t_lo", "t_hi"]]
    thr[k] = (float(lo), float(hi))
    # check we reproduce the published 2024 coverage
    t24 = oof[oof.fold == "val_2024"]
    cov = np.mean([band(p, lo, hi) != "unsure" for p in t24.p])
    if abs(cov - b.loc["test_2024_unseen", "coverage"]) > 1e-9:
        raise SystemExit(f"month {k}: iterations_oof_k{k}.csv no longer matches final_bands_k{k}.csv "
                         f"(2024 coverage {cov:.3f} vs {b.loc['test_2024_unseen', 'coverage']:.3f}). "
                         "Re-run `python model/final_model.py --k 3 6` after iterations.py, then build again.")
    oofs[k] = oof

ds3 = pd.read_csv(MT / "dataset_k3.csv").set_index("slug")
ds6 = pd.read_csv(MT / "dataset_k6.csv").set_index("slug")
SIG = ["max_wallets", "last_wallets", "early_retention", "early_new_wallet_share", "early_tx_per_wallet",
       "early_whale_share", "wallet_growth_slope", "last_to_max_ratio", "is_audited", "has_token"]

m3 = oofs[3][["slug", "fold", "y_sustained_12", "p", "mean_wallets_10_12", "window_max_wallets"]]
m6 = oofs[6][["slug", "p"]].rename(columns={"p": "p6"})
mm = m3.merge(m6, on="slug")
games = []
for row in mm.itertuples():
    s = row.slug
    if s not in series or s not in ds3.index:
        continue
    w = series[s]["w"][:13]
    if len(w) < 13:
        continue
    d3, d6 = ds3.loc[s], ds6.loc[s] if s in ds6.index else None
    games.append({
        "k": s, "n": names.get(s, s), "c": cats.get(s, "Other"),
        "lm": str(d3["launch_month"])[:7], "f": int(row.fold[-4:]), "y": int(row.y_sustained_12),
        "p3": r(row.p, 3), "p6": r(row.p6, 3),
        "b3": band(row.p, *thr[3]), "b6": band(row.p6, *thr[6]),
        "m": r(row.mean_wallets_10_12, 0), "pk": r(row.window_max_wallets, 0),
        "w": w,
        "s3": {c: r(d3[c], 3) for c in SIG if c in d3.index},
        "s6": {c: r(d6[c], 3) for c in SIG if d6 is not None and c in d6.index},
    })
model["oof"] = games

model["thr"] = {str(k): [r(v[0], 4), r(v[1], 4)] for k, v in thr.items()}


def table(path, cols=None):
    df = pd.read_csv(path)
    if cols:
        df = df[cols]
    return json.loads(df.to_json(orient="records", double_precision=4))


model["eval"] = {str(k): table(MT / f"final_eval_k{k}.csv") for k in (3, 6)}
model["bands"] = {str(k): table(MT / f"final_bands_k{k}.csv") for k in (3, 6)}
model["two_stage"] = table(MT / "final_two_stage.csv")
model["iters"] = {str(k): table(MT / f"iterations_k{k}.csv",
                                ["model", "iteration", "description", "auc", "ap_grid_mean"]) for k in (3, 6)}
# the journey as reported in model/MODEL_REPORT.md (grid-mean PR-AUC, pooled out-of-fold 2021–2024)
model["journey"] = [
    ["v1 boosted trees", "One gradient-boosted classifier on the early signals.", 0.547, 0.695],
    ["+ soft labels", "Train on how close each DApp came to the bar, not just pass or fail.", 0.572, 0.703],
    ["+ wallet-level features", "Acquisition shape, user quality and overlap, from 10 GB of wallet rows.", 0.580, 0.664],
    ["Pooled panel forecaster", "Forecast each DApp's wallets at months 10–12, then read off the chance of clearing the bar.", 0.629, 0.664],
    ["v2 blend", "Soft-label trees plus TVL, averaged with the panel forecaster.", 0.608, 0.689],
    ["Every extra data source", "TVL, token transfers and users' history before launch.", 0.580, 0.692],
    ["v3 nested ensemble", "The best forecasters and classifiers, averaged in log-odds and re-chosen for every test year.", 0.597, 0.717],
]
model["members"] = {
    "3": ["Panel AR forecaster", "Ridge forecaster with lags", "Szabo–Huberman (last month's wallets)", "Ridge forecaster"],
    "6": ["Boosted forecaster", "Boosted forecaster with lags", "v1 boosted trees", "Boosted forecaster, local weights"],
}

# the 2025 launches: scored by the production model, outcome not known yet
f3 = pd.read_csv(MT / "final_predictions_launch2025_k3.csv")
f6 = pd.read_csv(MT / "final_predictions_launch2025_k6.csv")[["slug", "p_success", "band"]]
f = f3.merge(f6, on="slug", how="left", suffixes=("_3", "_6"))
BMAP = {"likely_fail": "fail", "likely_success": "success", "uncertain": "unsure"}
model["future"] = [{
    "k": x.slug, "n": names.get(x.slug, x.slug), "c": x.category_group, "lm": str(x.launch_month)[:7],
    "pk": r(x.max_wallets, 0), "p3": r(x.p_success_3, 3), "b3": BMAP.get(x.band_3, x.band_3),
    "p6": r(x.p_success_6, 3), "b6": BMAP.get(x.band_6, x.band_6) if isinstance(x.band_6, str) else None,
} for x in f.itertuples()]

# ---------- directory: every DApp with on-chain activity ----------
succ = dict(zip(ds3.index, ds3["y_sustained_12"]))
p_of = {g["k"]: g["p3"] for g in games} | {g["k"]: g["p3"] for g in model["future"]}
dirs = []
for x in life.itertuples():
    if x.slug not in series:
        continue
    st = static[static.slug == x.slug]
    y = succ.get(x.slug)
    dirs.append({
        "k": x.slug, "n": x.name, "c": x.category_group, "sc": x.category, "lm": str(x.launch_month)[:7],
        "pk": r(x.peak_wallets, 0), "pm": str(x.peak_month)[:7], "ma": int(x.months_active),
        "l": x.lifecycle_label, "tok": bool(x.has_token), "tvl": r(x.tvl, 0),
        "w3": r(x.wallets_m3, 0), "w12": r(x.wallets_m12, 0),
        "s": None if y is None or not np.isfinite(y) else int(y), "p": p_of.get(x.slug),
        "nc": int(x.n_contracts) if np.isfinite(x.n_contracts) else None,
        "sym": None if st.empty or not isinstance(st.symbol.iloc[0], str) or st.symbol.iloc[0] == "-" else st.symbol.iloc[0],
    })
explore = {"months": ALL_MONTHS, "dir": dirs, "series": {d["k"]: series[d["k"]] for d in dirs}}

# ---------- ecosystem: category totals per month ----------
cm = pd.read_csv(V2 / "category_month.csv")
cm["month"] = cm["month"].str[:7]
eco = {}
for c, g in cm.groupby("category_group"):
    g = g.set_index("month").reindex(ALL_MONTHS)
    eco[c] = {m: [int(v) if np.isfinite(v) else 0 for v in g[col].fillna(0)]
              for m, col in [("wallets", "active_wallets"), ("tx", "tx_count"), ("gas", "gas_used"),
                             ("dapps", "active_dapps"), ("new", "newly_launched")]}
explore["eco"] = eco
lc = life.groupby(["launch_year", "lifecycle_label"]).size().unstack(fill_value=0)
explore["life_by_year"] = {str(int(yr)): {k: int(v) for k, v in row.items()} for yr, row in lc.iterrows()}

# ---------- the data tables ----------
tabs = []
for t in DICT.V2_TABLES:
    p = V2 / f"{t}.csv"
    if not p.exists():
        continue
    head = pd.read_csv(p, nrows=3)
    with open(p, "rb") as fh:
        n = sum(1 for _ in fh) - 1
    info = DICT.TABLE_INFO["v2"].get(t, {})
    tabs.append({"t": t, "rows": n, "desc": info.get("description", ""), "grain": info.get("grain", ""),
                 "keys": info.get("keys", []),
                 "cols": [[c, DICT.describe_column(c)] for c in head.columns],
                 "sample": json.loads(head.head(2).to_json(orient="values", double_precision=3))})
explore["tables"] = tabs
explore["rels"] = [x for x in DICT.RELATIONSHIPS if not x["from"].startswith("v1") and not x["to"].startswith("v1")]
explore["versions"] = DICT.METHODOLOGY

out = {"model": model, "explore": explore}

# the model's outputs for the backend API (/api/model/*), in a tracked folder so the deploy is self-contained
API_OUT.mkdir(parents=True, exist_ok=True)
pd.DataFrame([{k: g[k] for k in ("k", "n", "c", "lm", "f", "y", "p3", "p6", "b3", "b6", "m", "pk")} for g in games]).rename(
    columns={"k": "slug", "n": "name", "c": "category", "lm": "launch_month", "f": "test_year", "y": "success",
             "b3": "band3", "b6": "band6", "m": "mean_wallets_10_12", "pk": "peak_first3"}).to_csv(API_OUT / "predictions.csv", index=False)
pd.DataFrame(model["future"]).rename(columns={"k": "slug", "n": "name", "c": "category", "lm": "launch_month", "pk": "peak_wallets",
                                              "b3": "band3", "b6": "band6"}).to_csv(API_OUT / "forecast_2025.csv", index=False)
(API_OUT / "summary.json").write_text(json.dumps({k: model[k] for k in ("eval", "bands", "two_stage", "thr", "journey", "members")}, indent=1), encoding="utf-8")
OUT.write_text("window.MORE=" + json.dumps(out, separators=(",", ":"), allow_nan=False) + ";\n", encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size/1e3:.0f} KB): {len(games)} game DApps, "
      f"{len(model['future'])} 2025 launches, {len(dirs)} directory DApps, {len(tabs)} tables")
