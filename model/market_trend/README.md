# Ethereum market trend

Is the Ethereum market going up or down while a DApp is being observed, and does it look like it will still be going up when the observation window ends?

Every value uses only information available at the end of the last observed month (t = launch month + k − 1), so nothing comes from after the prediction point. This differs from a "what happens after month k" score: one of those built from realised data is leakage (see the test in `MODEL_REPORT.md`).

## Data

| Series | Source | History |
|---|---|---|
| ETH/USD close | Kraken, via `news_sentiment/data/eth_weekly.csv` | 2015 → |
| Ecosystem active wallets | our own panel (`dapp_data_v2/dapp_panel.csv`), summed over every DApp | 2020 → panel end |
| Ethereum chain TVL | DeFiLlama `v2/historicalChainTvl/Ethereum` | 2017-09 → |
| Crypto Fear & Greed Index | alternative.me `fng` API | 2018-02 → |

## Features (`data/market_trend_by_k.csv`, merged on `slug`, `k`)

| Column | Meaning |
|---|---|
| `mkt_eth_trend_window` | log change in ETH price over the window (at least the last 3 months) |
| `mkt_wallet_trend_window` | same for ecosystem active wallets |
| `mkt_tvl_trend_window` | same for Ethereum TVL |
| `mkt_fng_window` | mean Fear & Greed over the window |
| `mkt_trend_votes_end` | share of 4 signals (price, wallets, TVL, Fear & Greed, 3-month changes) pointing up at the end of the window |
| `mkt_trend_dir` | +1 up (≥ 3 of 4), −1 down (≤ 1 of 4), 0 mixed |
| `mkt_outlook_score` | P(market up over the next 3 months), as of the end of the window |
| `mkt_outlook_up` | 1 if `mkt_outlook_score` ≥ 0.5: "the market seems to be going up" |

`mkt_outlook_score` comes from a small logistic model on the trend signals. For month t it is trained only on months whose 3-month-ahead outcome was already known at t (an expanding window). "Market up" means the mean 3-month-ahead log change of ETH price and ecosystem wallets is positive. `data/market_monthly.csv` holds the same state for every month, and the panel forecasters join it on each origin month (`iterations.py`, iteration 6).

## How well does the outlook predict the market?

`data/outlook_backtest.csv` holds the out-of-sample check over 42 months, 3 months ahead:

| Rule | Hit rate |
|---|---|
| `mkt_outlook_up` | 33% |
| Trend votes ≥ 0.5 | 38% |
| Always predict the majority direction | 55% |

The market's 3-month direction **cannot** be predicted from its recent trend. Following the trend has done worse than a coin flip, because crypto regimes turn quickly. The features still describe the **current** state of the market correctly, so they are kept as model inputs. Whether that state helps predict DApp success is tested in `iterations.py`, and the results are in `MODEL_REPORT.md`.

## Run

```powershell
.\.venv\Scripts\python model\market_trend\fetch_market_data.py   # --refresh to re-download
.\.venv\Scripts\python model\market_trend\build_market_trend.py
```
