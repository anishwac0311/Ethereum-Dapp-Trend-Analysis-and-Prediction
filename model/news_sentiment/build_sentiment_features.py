"""Transformer-sentiment features per DApp and window k (merged on slug, k by features.py).

Inputs
  data/articles_tf_scored.csv   FinBERT score of every corpus headline (transformer_sentiment.py --corpus)
  data/articles_scored.csv      Ethereum relevance and event clusters (build_features.py)
  data/dapp_articles.csv        scraped DApp articles: headline + sentences naming the DApp
                                (scrape_dapp_articles.py); scored here with FinBERT

Timing: window k = calendar months 0..k-1 after launch, the same as the on-chain features.
An article counts only if it was published in or before month k-1 (or in the 6 months
before launch for the *_pre6m columns). Nothing after the window is used.

Features (data/dapp_sentiment_by_k.csv)
  Ethereum news mood during the window (same for DApps launched in the same month)
    tf_eth_sent          mean FinBERT score (-1..1) of Ethereum news, one article per event
    tf_eth_neg_share     share of those articles scored negative (< -0.2)
    tf_eth_sent_trend    last window month's mean minus the 3 months before launch
  Coverage of the DApp itself (scraped article text, not just headlines)
    tf_dapp_log_articles_window   log(1 + articles naming the DApp in the window)
    tf_dapp_log_articles_pre6m    same, 6 months before launch (pre-launch attention)
    tf_dapp_log_outlets_window    log(1 + distinct outlets covering it in the window)
    tf_dapp_sent_window           mean FinBERT score of the DApp sentences; blank if no article
    tf_dapp_neg_share_window      share of its articles scored negative; blank if no article
    tf_dapp_sent_pre6m            mean score of pre-launch coverage; blank if none

  python model/news_sentiment/transformer_sentiment.py --corpus
  python model/news_sentiment/scrape_dapp_articles.py --all
  python model/news_sentiment/build_sentiment_features.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import DATA, LIFECYCLE_CSV
from transformer_sentiment import SentimentModel

ETH_REL = 0.7
NEG = -0.2
KMAX = 9
OUT = DATA / "dapp_sentiment_by_k.csv"
ARTICLES_OUT = DATA / "dapp_articles_scored.csv"

TF_SENTIMENT_FEATURES = [
    "tf_eth_sent", "tf_eth_neg_share", "tf_eth_sent_trend",
    "tf_dapp_log_articles_window", "tf_dapp_log_articles_pre6m", "tf_dapp_log_outlets_window",
    "tf_dapp_sent_window", "tf_dapp_neg_share_window", "tf_dapp_sent_pre6m",
]


def eth_monthly() -> pd.DataFrame:
    tf = pd.read_csv(DATA / "articles_tf_scored.csv", usecols=["url", "tf_score"]).drop_duplicates("url")
    sc = pd.read_csv(DATA / "articles_scored.csv",
                     usecols=["url", "month", "eth_relevance", "is_cluster_lead"]).drop_duplicates("url")
    d = sc.merge(tf, on="url", how="inner")
    d = d[d["is_cluster_lead"].astype(bool) & (d["eth_relevance"] >= ETH_REL) & d["tf_score"].notna()]
    g = d.groupby(d["month"].astype(str))
    return pd.DataFrame({"sum": g["tf_score"].sum(), "n": g.size(),
                         "neg": g["tf_score"].apply(lambda s: (s < NEG).sum())})


def dapp_articles() -> pd.DataFrame:
    path = DATA / "dapp_articles.csv"
    if not path.exists():
        print("  warn: data/dapp_articles.csv missing (run scrape_dapp_articles.py); DApp columns blank")
        return pd.DataFrame(columns=["slug", "url", "domain", "month", "tf"])
    a = pd.read_csv(path)
    a = a[a["month"].notna() & a["dapp_text"].notna()].copy()
    a["tf"] = SentimentModel("finbert", max_length=256, batch_size=32).score(
        a["dapp_text"].tolist(), progress=True)["score"].values
    a.to_csv(ARTICLES_OUT, index=False)
    return a


def months(launch: pd.Period, lo: int, hi: int) -> list[str]:
    return [str(launch + i) for i in range(lo, hi + 1)]


def build() -> pd.DataFrame:
    em = eth_monthly()
    arts = dapp_articles()
    by_slug = {s: g for s, g in arts.groupby("slug")}
    life = pd.read_csv(LIFECYCLE_CSV)
    rows = []
    for r in life.itertuples(index=False):
        if pd.isna(r.launch_month):
            continue
        launch = pd.Period(r.launch_month, "M")
        g = by_slug.get(r.slug)
        for k in range(1, KMAX + 1):
            win, pre3, pre6 = months(launch, 0, k - 1), months(launch, -3, -1), months(launch, -6, -1)
            W = em.reindex(win)
            n = W["n"].sum()
            P = em.reindex(pre3)
            L = em.reindex([win[-1]])
            row = {"slug": r.slug, "k": k,
                   "tf_eth_sent": W["sum"].sum() / n if n else np.nan,
                   "tf_eth_neg_share": W["neg"].sum() / n if n else np.nan}
            pn, ln = P["n"].sum(), L["n"].sum()
            row["tf_eth_sent_trend"] = (L["sum"].sum() / ln - P["sum"].sum() / pn) if (pn and ln) else np.nan
            if g is not None:
                gw, gp = g[g["month"].isin(win)], g[g["month"].isin(pre6)]
            else:
                gw = gp = arts.iloc[0:0]
            row.update({
                "tf_dapp_log_articles_window": float(np.log1p(len(gw))),
                "tf_dapp_log_articles_pre6m": float(np.log1p(len(gp))),
                "tf_dapp_log_outlets_window": float(np.log1p(gw["domain"].nunique())),
                "tf_dapp_sent_window": gw["tf"].mean() if len(gw) else np.nan,
                "tf_dapp_neg_share_window": (gw["tf"] < NEG).mean() if len(gw) else np.nan,
                "tf_dapp_sent_pre6m": gp["tf"].mean() if len(gp) else np.nan,
            })
            rows.append(row)
    out = pd.DataFrame(rows)[["slug", "k", *TF_SENTIMENT_FEATURES]]
    out.to_csv(OUT, index=False)
    k3 = out[out["k"] == 3]
    print(f"saved {OUT.name}: {len(out):,} rows")
    print("k=3 coverage:\n" + k3[TF_SENTIMENT_FEATURES].notna().mean().round(3).to_string())
    print(f"k=3 DApps with >=1 article in window: {(k3['tf_dapp_log_articles_window'] > 0).sum()}")
    return out


if __name__ == "__main__":
    build()
