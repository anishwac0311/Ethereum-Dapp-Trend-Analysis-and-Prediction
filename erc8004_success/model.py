"""Step 6: can the first WINDOW days tell which agents will be successful?

Same protocol as the DApp model (model/robust_eval.py), at agent scale:
  * expanding folds: validate on each operator-start month, train on all earlier months,
    so copies and sibling agents of one operator never straddle a split (the DApp folds
    group by parent_protocol)
  * pooled out-of-fold predictions; success as a range: PR-AUC at every (counterparties
    T, relative rho) grid cell, headline = grid-mean PR-AUC, plus Spearman with log
    label-window counterparties (no cutoff)
  * target = config.MODEL_TARGET (y_retained until y_sustained has enough positives)
  * paired bootstrap clustered by operator: delta target PR-AUC and grid-mean PR-AUC vs
    Szabo-Huberman (grid-mean is dominated by strict cells while positives are this rare)
  * models: persistence, Szabo-Huberman (log early counterparties), readiness-only logistic
    (registration-file layers), L2 logistic, HGB, soft-label HGB

Also writes drivers.csv, the descriptive answer to "what do successful agents look like"
(success rate with / without each trait), and scores the young cohorts that cannot be
labelled yet.

  python erc8004_success/model.py
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from build_dataset import FEATURES, FEATURES_FILE
from common import out_dir
from config import GRID_CP, GRID_REL, MODEL_TARGET, REF_CP, REF_REL
from labels import sustained_at

Y = MODEL_TARGET
N_BOOT = 500
READINESS = [c for c in FEATURES_FILE if c != "file_imputed"]


def _lr(cols):
    # strong L2: with a handful of positives per fold, C=0.3 fit fold-specific quirks (OOF AUC < 0.5)
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.003, max_iter=3000, class_weight="balanced"))


def _hgb(balanced=True):
    return HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, l2_regularization=1.0,
                                          min_samples_leaf=20, random_state=0,
                                          class_weight="balanced" if balanced else None)


def fit_soft(tr, va, cols):
    """model/robust_eval.train_soft: each row is a positive with weight s and a negative with
    weight 1 - s, positives reweighted to balance."""
    s = tr["y_soft"].clip(0, 1).values
    X = pd.concat([tr[cols]] * 2, ignore_index=True)
    y = np.r_[np.ones(len(tr)), np.zeros(len(tr))]
    w = np.r_[s, 1 - s]
    pos, neg = w[y == 1].sum(), w[y == 0].sum()
    w = np.where(y == 1, w * (neg / max(pos, 1e-9)), w)
    keep = w > 1e-6
    m = _hgb(balanced=False)
    m.fit(X[keep], y[keep], sample_weight=w[keep])
    return m.predict_proba(va[cols])[:, 1]


MODELS = {
    "persistence": lambda tr, va: va["early_cp"].values + 0.01 * va["log_fb_all_w"].values,
    "szabo": lambda tr, va: _lr(["x"]).fit(np.log1p(tr[["early_cp"]]), tr[Y]).predict_proba(np.log1p(va[["early_cp"]]))[:, 1],
    "readiness_lr": lambda tr, va: _lr(READINESS).fit(tr[READINESS], tr[Y]).predict_proba(va[READINESS])[:, 1],
    "lr": lambda tr, va: _lr(FEATURES).fit(tr[FEATURES], tr[Y]).predict_proba(va[FEATURES])[:, 1],
    "hgb": lambda tr, va: _hgb().fit(tr[FEATURES], tr[Y]).predict_proba(va[FEATURES])[:, 1],
    "hgb_soft": lambda tr, va: fit_soft(tr, va, FEATURES),
}


def load() -> pd.DataFrame:
    ds = pd.read_csv(out_dir() / "dataset.csv", low_memory=False)
    ds[FEATURES] = ds[FEATURES].astype(float).fillna(ds[FEATURES].median()).fillna(0)
    return ds


def oof(ds: pd.DataFrame) -> pd.DataFrame:
    months = sorted(ds["operator_month"].unique())
    parts = []
    for m in months[1:]:
        tr, va = ds[ds["operator_month"] < m], ds[ds["operator_month"] == m]
        if tr[Y].sum() < 3 or len(va) < 20:
            continue
        p = va[list(dict.fromkeys(["chain", "agentId", "operator_id", "operator_month", "label_cp",
                                   "early_cp_scaled", "y_log_cp", Y, "y_sustained", "y_sustained_alive",
                                   "y_tier"]))].copy()
        for name, fn in MODELS.items():
            p[name] = fn(tr, va)
        parts.append(p)
        print(f"  fold {m}: train {len(tr):,} ({int(tr[Y].sum())} pos), val {len(va):,} ({int(va[Y].sum())} pos)")
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def _ap(y, p):
    return average_precision_score(y, p) if 0 < y.sum() < len(y) else np.nan


def grid_ap(o: pd.DataFrame, model: str) -> dict:
    return {(T, r): _ap(sustained_at(o, T, r).values.astype(int), o[model].values)
            for T in GRID_CP for r in GRID_REL}


def bootstrap(o: pd.DataFrame, ref: str = "szabo", seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ops = o["operator_id"].values
    uniq = np.unique(ops)
    idx_by = {g: np.where(ops == g)[0] for g in uniq}
    d = {m: [] for m in MODELS if m != ref}
    t = {m: [] for m in d}
    for _ in range(N_BOOT):
        idx = np.concatenate([idx_by[g] for g in rng.choice(uniq, len(uniq), replace=True)])
        b = o.iloc[idx]
        g_ref = np.nanmean(list(grid_ap(b, ref).values()))
        t_ref = _ap(b[Y].values, b[ref].values)
        for m in d:
            d[m].append(np.nanmean(list(grid_ap(b, m).values())) - g_ref)
            t[m].append(_ap(b[Y].values, b[m].values) - t_ref)
    return pd.DataFrame([{"model": m, "vs": ref,
                          "d_target_ap": np.nanmean(t[m]), "t_lo": np.nanquantile(t[m], .025),
                          "t_hi": np.nanquantile(t[m], .975), "p_better_target": float(np.mean(np.array(t[m]) > 0)),
                          "d_grid_ap": np.nanmean(v), "lo": np.nanquantile(v, .025),
                          "hi": np.nanquantile(v, .975), "p_better": float(np.mean(np.array(v) > 0))}
                         for m, v in d.items()])


def evaluate(o: pd.DataFrame) -> pd.DataFrame:
    rows = []
    k = int(o[Y].sum())
    for m in MODELS:
        g = grid_ap(o, m)
        top = o.nlargest(max(k, 1), m)
        rows.append({"model": m, "n": len(o), "n_pos": k, "base_rate": o[Y].mean(),
                     "roc_auc": roc_auc_score(o[Y], o[m]) if 0 < k < len(o) else np.nan,
                     "pr_auc_target": _ap(o[Y].values, o[m].values),
                     "pr_auc_sustained": g[(REF_CP, REF_REL)], "grid_mean_pr_auc": np.nanmean(list(g.values())),
                     "precision_at_k": top[Y].mean(),
                     "pr_auc_alive": _ap(o["y_sustained_alive"].values, o[m].values),
                     "spearman_log_cp": spearmanr(o[m], o["y_log_cp"]).statistic})
    return pd.DataFrame(rows)


def drivers(ds: pd.DataFrame) -> pd.DataFrame:
    """Success rate with vs without each trait (binary features) or top vs bottom half."""
    rows = []
    base = ds[Y].mean()
    for c in FEATURES:
        x = ds[c]
        hi = x > 0 if x.nunique() <= 2 else x > x.median()
        if hi.sum() < 10 or (~hi).sum() < 10:
            continue
        r1, r0 = ds.loc[hi, Y].mean(), ds.loc[~hi, Y].mean()
        rows.append({"feature": c, "split": "has" if x.nunique() <= 2 else "above median",
                     "n_with": int(hi.sum()), "rate_with": r1, "rate_without": r0,
                     "lift": r1 / base if base else np.nan,
                     "share_of_successes_with": ds.loc[hi, Y].sum() / max(ds[Y].sum(), 1),
                     "univariate_auc": roc_auc_score(ds[Y], x) if 0 < ds[Y].sum() < len(ds) else np.nan})
    return pd.DataFrame(rows).sort_values("lift", ascending=False)


def main() -> None:
    out = out_dir()
    ds = load()
    print(f"dataset: {len(ds):,} eligible representatives, {int(ds[Y].sum())} successes "
          f"({ds[Y].mean():.3%}); months {sorted(ds['operator_month'].unique())}")
    dr = drivers(ds)
    dr.to_csv(out / "drivers.csv", index=False)
    print("\nwhat successful agents look like (top lifts):\n" + dr.head(15).round(4).to_string(index=False))

    o = oof(ds)
    if o.empty or o[Y].sum() < 3:
        print("\ntoo few out-of-fold positives to evaluate models; see drivers.csv")
        return
    o.to_csv(out / "oof_predictions.csv", index=False)
    ev = evaluate(o)
    bs = bootstrap(o)
    ev.to_csv(out / "model_eval.csv", index=False)
    bs.to_csv(out / "model_bootstrap.csv", index=False)
    print("\npooled out-of-fold:\n" + ev.round(3).to_string(index=False))
    print("\nbootstrap vs szabo (target PR-AUC and grid-mean PR-AUC):\n" + bs.round(3).to_string(index=False))

    m = _hgb().fit(ds[FEATURES], ds[Y])
    imp = permutation_importance(m, ds[FEATURES], ds[Y], scoring="average_precision", n_repeats=5, random_state=0)
    pi = pd.DataFrame({"feature": FEATURES, "importance": imp.importances_mean}).sort_values("importance", ascending=False)
    pi.to_csv(out / "permutation_importance.csv", index=False)

    allx = pd.read_csv(out / "agents_all.csv", low_memory=False)
    young = allx[(allx["eligible"] == 0) & (allx["is_rep"] == 1)].copy()
    if len(young):
        young[FEATURES] = young[FEATURES].astype(float).fillna(ds[FEATURES].median()).fillna(0)
        young["p_success"] = m.predict_proba(young[FEATURES])[:, 1]
        young.sort_values("p_success", ascending=False)[
            ["chain", "agentId", "name", "operator_id", "reg_month", "deployed", "early_cp", "alive_now", "p_success"]
        ].head(500).to_csv(out / "predictions_young.csv", index=False)
    (out / "model_summary.json").write_text(json.dumps(
        {"eval": ev.round(4).to_dict("records"), "bootstrap": bs.round(4).to_dict("records"),
         "top_importance": pi.head(10).round(4).to_dict("records")}, indent=2))


if __name__ == "__main__":
    main()
