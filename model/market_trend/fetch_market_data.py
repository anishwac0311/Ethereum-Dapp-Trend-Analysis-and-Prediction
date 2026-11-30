"""Download daily market series used by the market-trend features. Cached in data/.

Sources (all public, no key):
  Crypto Fear & Greed Index   https://api.alternative.me/fng/          daily, 2018-02 ->
  DeFiLlama Ethereum TVL      https://api.llama.fi/v2/historicalChainTvl/Ethereum   daily, 2018 ->
ETH/USD prices come from model/news_sentiment/data/eth_weekly.csv (Kraken, fetch_prices.py).

  python model/market_trend/fetch_market_data.py            # uses cache if present
  python model/market_trend/fetch_market_data.py --refresh
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import requests

PKG = Path(__file__).resolve().parent
DATA = PKG / "data"
DATA.mkdir(parents=True, exist_ok=True)
FNG_CSV = DATA / "fear_greed_daily.csv"
TVL_CSV = DATA / "eth_chain_tvl_daily.csv"
UA = {"User-Agent": "Mozilla/5.0 (compatible; dapp-research-market-pipeline/1.0)"}


def fetch_fear_greed() -> pd.DataFrame:
    r = requests.get("https://api.alternative.me/fng/?limit=0&format=json", headers=UA, timeout=60)
    r.raise_for_status()
    d = pd.DataFrame(r.json()["data"])
    d["date"] = pd.to_datetime(d["timestamp"].astype(int), unit="s").dt.normalize()
    d["fng"] = d["value"].astype(float)
    return d[["date", "fng", "value_classification"]].sort_values("date").reset_index(drop=True)


def fetch_chain_tvl() -> pd.DataFrame:
    r = requests.get("https://api.llama.fi/v2/historicalChainTvl/Ethereum", headers=UA, timeout=60)
    r.raise_for_status()
    d = pd.DataFrame(r.json())
    d["date"] = pd.to_datetime(d["date"].astype(int), unit="s").dt.normalize()
    return d.rename(columns={"tvl": "eth_tvl_usd"})[["date", "eth_tvl_usd"]].sort_values("date")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    for path, fn in ((FNG_CSV, fetch_fear_greed), (TVL_CSV, fetch_chain_tvl)):
        if path.exists() and not args.refresh:
            print(f"cached {path.name}")
            continue
        df = fn()
        df.to_csv(path, index=False)
        print(f"saved {path.name}: {len(df):,} days, {df['date'].min().date()} -> {df['date'].max().date()}")


if __name__ == "__main__":
    main()
