"""Ethereum market-trend features: is the market going up or down during the window,
and does it look like it will still be going up at the end of it?

Everything is computed from information available at the end of the last observed month
(t = launch month + k - 1). Nothing after t is used, so the features are leakage-safe
and can be computed for a live DApp on the day it is scored.

Monthly market series (data/market_monthly.csv):
  eth_close      ETH/USD close (Kraken, news_sentiment/data/eth_weekly.csv)
  eco_wallets    active wallets summed over every DApp in the panel (our own on-chain data)
  eth_tvl        DeFiLlama Ethereum chain TVL, monthly mean
  fng            Crypto Fear & Greed Index, monthly mean (0 = extreme fear, 100 = extreme greed)

Monthly trend state at month t (data/market_monthly.csv, used by the panel forecasters):
  mkt_eth_ret_3m, mkt_wallet_ret_3m, mkt_tvl_ret_3m   log change over the last 3 months
  mkt_fng, mkt_fng_chg_3m                               sentiment level and its 3-month change
  mkt_trend_votes                                       share of the 4 signals pointing up
  mkt_outlook_score                                     P(market up over the next 3 months)
  mkt_outlook_up                                        1 if mkt_outlook_score >= 0.5

mkt_outlook_score is a small logistic model. For month t it is trained only on months s
with s + 3 <= t, whose 3-month-ahead outcome was already known at t (expanding window).
"Market up" = mean of the 3-month-ahead log change of ETH price and ecosystem wallets > 0.
Before 24 training months exist, the score falls back to mkt_trend_votes.

Per DApp and window k (data/market_trend_by_k.csv, merged on slug and k):
  mkt_eth_trend_window, mkt_wallet_trend_window, mkt_tvl_trend_window
      log change over the window (at least the last 3 months, so k=1 has a trend)
  mkt_fng_window        mean Fear & Greed over the window
  mkt_trend_votes_end   share of signals pointing up at the end of the window
  mkt_trend_dir         +1 up (votes >= 0.75), -1 down (<= 0.25), 0 mixed
  mkt_outlook_score     P(market up over the next 3 months), as of the end of the window
  mkt_outlook_up        1 if the market "seems to be going up" at the end of the window

  python model/market_trend/fetch_market_data.py
  python model/market_trend/build_market_trend.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

PKG = Path(__file__).resolve().parent
sys.path.insert(0, str(PKG.parent))
from common import load_lifecycle, load_panel  # noqa: E402

DATA = PKG / "data"
ETH_WEEKLY = PKG.parent / "news_sentiment" / "data" / "eth_weekly.csv"
FNG_CSV = DATA / "fear_greed_daily.csv"
TVL_CSV = DATA / "eth_chain_tvl_daily.csv"
MONTHLY_CSV = DATA / "market_monthly.csv"
BY_K_CSV = DATA / "market_trend_by_k.csv"

HORIZON = 3          # months ahead for the outlook target
MIN_TRAIN = 24       # months of history before the outlook model is used
UP_THRESHOLD = 0.5   # P(up) cut-off for mkt_outlook_up
KMAX = 9

SIGNALS = ["mkt_eth_ret_3m", "mkt_wallet_ret_3m", "mkt_tvl_ret_3m", "mkt_fng_chg_3m"]
OUTLOOK_X = SIGNALS + ["mkt_fng", "mkt_eth_ret_6m"]
MONTHLY_FEATURES = SIGNALS + ["mkt_fng", "mkt_trend_votes", "mkt_outlook_score"]
MARKET_TREND_FEATURES = [
    "mkt_eth_trend_window", "mkt_wallet_trend_window", "mkt_tvl_trend_window",
    "mkt_fng_window", "mkt_trend_votes_end", "mkt_trend_dir",
    "mkt_outlook_score", "mkt_outlook_up",
]


def _monthly_mean(df: pd.DataFrame, col: str) -> pd.Series:
    d = df.copy()
    d["month"] = pd.to_datetime(d["date"]).dt.to_period("M").dt.to_timestamp()
    return d.groupby("month")[col].mean()


def market_monthly() -> pd.DataFrame:
    if not (FNG_CSV.exists() and TVL_CSV.exists()):
        raise SystemExit("missing market data: run model/market_trend/fetch_market_data.py first")
    eth = pd.read_csv(ETH_WEEKLY)
    eth["month"] = pd.to_datetime(eth["date"]).dt.to_period("M").dt.to_timestamp()
    eth_close = eth.groupby("month")["close"].last()

    panel = load_panel()
    panel["month"] = pd.to_datetime(panel["month"]).dt.to_period("M").dt.to_timestamp()
    eco = panel.groupby("month")["active_wallets"].sum()

    m = pd.DataFrame({
        "eth_close": eth_close,
        "eco_wallets": eco,
        "eth_tvl": _monthly_mean(pd.read_csv(TVL_CSV), "eth_tvl_usd"),
        "fng": _monthly_mean(pd.read_csv(FNG_CSV), "fng"),
    }).sort_index()
    m = m[m.index >= "2018-01-01"]
    # the panel's last month can be partial; drop wallet values for incomplete trailing months
    m.loc[m.index > panel["month"].max(), "eco_wallets"] = np.nan

    lg = np.log(m[["eth_close", "eco_wallets", "eth_tvl"]].where(lambda x: x > 0))
    m["mkt_eth_ret_3m"] = lg["eth_close"].diff(3)
    m["mkt_eth_ret_6m"] = lg["eth_close"].diff(6)
    m["mkt_wallet_ret_3m"] = lg["eco_wallets"].diff(3)
    m["mkt_tvl_ret_3m"] = lg["eth_tvl"].diff(3)
    m["mkt_fng"] = m["fng"]
    m["mkt_fng_chg_3m"] = m["fng"].diff(3)
    m["mkt_trend_votes"] = (m[SIGNALS] > 0).where(m[SIGNALS].notna()).mean(axis=1)

    # outlook target: known only HORIZON months later
    fwd = pd.concat([lg["eth_close"].shift(-HORIZON) - lg["eth_close"],
                     lg["eco_wallets"].shift(-HORIZON) - lg["eco_wallets"]], axis=1).mean(axis=1, skipna=False)
    m["_y_up"] = (fwd > 0).astype(float).where(fwd.notna())
    m["mkt_outlook_score"] = _expanding_outlook(m)
    m["mkt_outlook_up"] = (m["mkt_outlook_score"] >= UP_THRESHOLD).astype(float).where(
        m["mkt_outlook_score"].notna())
    return m


def _expanding_outlook(m: pd.DataFrame) -> pd.Series:
    """P(up over next HORIZON months) at each month, trained only on outcomes known by then."""
    idx = list(m.index)
    out = pd.Series(np.nan, index=m.index)
    X_all = m[OUTLOOK_X]
    for i, t in enumerate(idx):
        known = [s for j, s in enumerate(idx) if j + HORIZON <= i]
        tr = m.loc[known]
        tr = tr[tr["_y_up"].notna() & X_all.loc[known].notna().all(axis=1)]
        x_t = X_all.loc[[t]]
        if len(tr) >= MIN_TRAIN and tr["_y_up"].nunique() == 2 and x_t.notna().any(axis=1).iloc[0]:
            x_t = x_t.fillna(tr[OUTLOOK_X].mean())  # e.g. wallets after the panel ends
            sc = StandardScaler().fit(tr[OUTLOOK_X])
            lr = LogisticRegression(C=0.5).fit(sc.transform(tr[OUTLOOK_X]), tr["_y_up"])
            out[t] = float(lr.predict_proba(sc.transform(x_t))[:, 1][0])
        else:
            out[t] = m.at[t, "mkt_trend_votes"]
    return out


def outlook_backtest(m: pd.DataFrame) -> dict:
    """Out-of-sample hit rate of mkt_outlook_up vs. the realised direction."""
    ok = m["_y_up"].notna() & m["mkt_outlook_score"].notna()
    s = m[ok]
    s = s.iloc[MIN_TRAIN + HORIZON:]  # months where the model (not the fallback) was used
    hit = float(((s["mkt_outlook_score"] >= UP_THRESHOLD) == (s["_y_up"] == 1)).mean())
    base = float(max(s["_y_up"].mean(), 1 - s["_y_up"].mean()))
    votes = float(((s["mkt_trend_votes"] >= 0.5) == (s["_y_up"] == 1)).mean())
    return {"months": len(s), "outlook_hit_rate": hit, "trend_votes_hit_rate": votes,
            "majority_class_rate": base}


def by_k(m: pd.DataFrame) -> pd.DataFrame:
    life = load_lifecycle()
    lg = np.log(m[["eth_close", "eco_wallets", "eth_tvl"]].where(lambda x: x > 0))
    rows = []
    for r in life.itertuples(index=False):
        if pd.isna(r.launch_month):
            continue
        launch = pd.Timestamp(r.launch_month).to_period("M").to_timestamp()
        for k in range(1, KMAX + 1):
            t = launch + pd.DateOffset(months=k - 1)
            L = max(k, 3)
            t0 = t - pd.DateOffset(months=L)
            win = pd.date_range(launch, t, freq="MS")

            def chg(col):
                if t not in lg.index or t0 not in lg.index:
                    return np.nan
                return float(lg.at[t, col] - lg.at[t0, col])

            row = {"slug": r.slug, "k": k,
                   "mkt_eth_trend_window": chg("eth_close"),
                   "mkt_wallet_trend_window": chg("eco_wallets"),
                   "mkt_tvl_trend_window": chg("eth_tvl"),
                   "mkt_fng_window": float(m["fng"].reindex(win).mean())}
            if t in m.index:
                v = m.at[t, "mkt_trend_votes"]
                row["mkt_trend_votes_end"] = v
                row["mkt_trend_dir"] = np.nan if pd.isna(v) else (1 if v >= 0.75 else (-1 if v <= 0.25 else 0))
                row["mkt_outlook_score"] = m.at[t, "mkt_outlook_score"]
                row["mkt_outlook_up"] = m.at[t, "mkt_outlook_up"]
            rows.append(row)
    out = pd.DataFrame(rows)
    for c in MARKET_TREND_FEATURES:
        if c not in out.columns:
            out[c] = np.nan
    return out[["slug", "k", *MARKET_TREND_FEATURES]]


def main() -> None:
    m = market_monthly()
    keep = ["eth_close", "eco_wallets", "eth_tvl", "fng", "mkt_eth_ret_6m", *MONTHLY_FEATURES, "mkt_outlook_up"]
    mm = m[keep].reset_index().rename(columns={"index": "month"})
    mm.to_csv(MONTHLY_CSV, index=False)
    print(f"saved {MONTHLY_CSV.name}: {len(mm)} months")
    bt = outlook_backtest(m)
    print("outlook backtest (out-of-sample, 3 months ahead): "
          + ", ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in bt.items()))
    pd.DataFrame([bt]).to_csv(DATA / "outlook_backtest.csv", index=False)
    bk = by_k(m)
    bk.to_csv(BY_K_CSV, index=False)
    k3 = bk[bk["k"] == 3]
    print(f"saved {BY_K_CSV.name}: {len(bk):,} rows")
    print("k=3 coverage:\n" + k3[MARKET_TREND_FEATURES].notna().mean().round(3).to_string())
    print("k=3 mkt_trend_dir counts:", k3["mkt_trend_dir"].value_counts().to_dict())
    print("latest month state:")
    print(mm.tail(3)[["month", "mkt_trend_votes", "mkt_outlook_score", "mkt_outlook_up"]].to_string(index=False))


if __name__ == "__main__":
    main()
