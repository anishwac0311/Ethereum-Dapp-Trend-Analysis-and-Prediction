"""What counts as a successful ERC-8004 agent: post-window labels.

The DApp model (model/labels.py) calls a launch successful when, after the observation
window, it still has real users at scale (>= 1k wallets in months 10-12) and has not faded
(>= 25% of its early peak). The agent version keeps that shape and changes the unit of
usage, following what the 2026 measurement work says actually separates working agents
from the ~99% of registrations that are placeholders or copies:

  * usage = distinct GENUINE counterparties: Sybil-screened feedback clients (sybil.py)
    plus payers whose USDC reached the agent wallet as an x402 / EIP-3009 settlement
    (collect_payments.py). Raw feedback counts and averages are never used.
  * the unit is a deduplicated agent: one representative per copy cluster (dedup.py).
  * timing: features use days [0, WINDOW); the outcome is days [LABEL[0], LABEL[1]),
    the agent-scale analogue of "months 10-12 after a 3-month window".
  * reachability (an MCP / A2A endpoint answers today) is reported as a tier and as a
    variant label, not folded into the primary one, because probes only exist from now on.

Labels (eligible = registered at least LABEL[1] days before the data end):
  y_sustained     label_cp >= REF_CP and the label-window rate >= REF_REL x the early rate
  y_sustained_alive  y_sustained and an endpoint answered in the latest probe
  y_retained      label_cp >= 1 and the same relative rule: still genuinely used in months 3-6.
                  The modelling target while y_sustained has too few positives to evaluate
                  (54 of 38,777 eligible agents in the first build)
  y_soft          logistic ramp on log counterparties around SOFT_CENTER x relative ramp
  y_tier          0 dead, 1 alive (answers, no genuine usage), 2 used (>= 1 counterparty),
                  3 sustained, 4 breakout (sustained and >= BREAKOUT_CP counterparties or
                  >= BREAKOUT_USD paid in the label window)
  grid            sustained_at(T, rho) for T in GRID_CP, rho in GRID_REL (evaluation only)

sustained_at / soft_label / success_tier mirror model/labels.py (same rules, agent-scale
constants). model/labels.py can't be imported here because both packages have a common.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import (BREAKOUT_CP, BREAKOUT_USD, LABEL, REF_CP, REF_REL, SOFT_CENTER, SOFT_SCALE,
                    WINDOW)

M_COL, MAX_COL = "label_cp", "early_cp_scaled"


def sustained_at(df: pd.DataFrame, abs_cp: float, rel: float, m_col: str = M_COL,
                 max_col: str = MAX_COL) -> pd.Series:
    """Same rule as model/labels.sustained_at: absolute AND relative persistence."""
    m = df[m_col].astype(float)
    mx = df[max_col].astype(float)
    y = ((m >= abs_cp) & (m >= rel * mx)).astype(float)
    return y.where(m.notna() & mx.notna())


def soft_label(df: pd.DataFrame, m_col: str = M_COL, max_col: str = MAX_COL,
               rel_lo: float = 0.15, rel_hi: float = 0.40) -> pd.Series:
    """model/labels.soft_label on counterparties. One change: an agent with no early
    counterparties cannot fade, so its relative ramp is 1 (late starters are common for
    agents; for DApps the window max was almost never 0)."""
    m = df[m_col].astype(float)
    mx = df[max_col].astype(float)
    z = (np.log(m.clip(lower=0.5)) - np.log(SOFT_CENTER)) / SOFT_SCALE
    a = 1.0 / (1.0 + np.exp(-z))
    a = a.where(m > 0, 0.0)
    ratio = m / mx.where(mx > 0)
    r = ((ratio - rel_lo) / (rel_hi - rel_lo)).clip(0, 1).fillna(1.0)
    return (a * r).where(m.notna() & mx.notna())


def success_tier(df: pd.DataFrame) -> pd.Series:
    t = pd.Series(0.0, index=df.index)
    t[df["alive_now"] == 1] = 1
    t[df["label_cp"] >= 1] = 2
    t[df["y_sustained"] == 1] = 3
    t[(df["y_sustained"] == 1) & ((df["label_cp"] >= BREAKOUT_CP) | (df["label_usd"] >= BREAKOUT_USD))] = 4
    return t


def counterparty_events(fb: pd.DataFrame, pay: pd.DataFrame) -> pd.DataFrame:
    """One row per (agent, counterparty, time): genuine feedback clients and x402 payers."""
    a = fb[fb["genuine"] == 1][["chain", "agentId", "client", "ts"]].rename(columns={"client": "cp"})
    a["source"], a["usd"] = "feedback", 0.0
    b = pay[["chain", "agentId", "payer", "ts", "usd"]].rename(columns={"payer": "cp"})
    b["source"] = "payment"
    return pd.concat([a, b], ignore_index=True)


def window_counts(ev: pd.DataFrame, reg_ts: pd.Series, lo_d: float, hi_d: float, prefix: str) -> pd.DataFrame:
    """Distinct counterparties, payers, feedback clients and USD in [lo_d, hi_d) days."""
    e = ev.join(reg_ts.rename("reg_ts"), on=["chain", "agentId"])
    age = (e["ts"] - e["reg_ts"]) / 86400
    e = e[(age >= lo_d) & (age < hi_d)]
    g = e.groupby(["chain", "agentId"])
    out = pd.DataFrame({
        f"{prefix}_cp": g["cp"].nunique(),
        f"{prefix}_payers": e[e["source"] == "payment"].groupby(["chain", "agentId"])["cp"].nunique(),
        f"{prefix}_fb_clients": e[e["source"] == "feedback"].groupby(["chain", "agentId"])["cp"].nunique(),
        f"{prefix}_usd": g["usd"].sum(),
    })
    return out


def build_labels(ag: pd.DataFrame, ev: pd.DataFrame, alive: pd.Series, data_end: int) -> pd.DataFrame:
    """ag: agents indexed by (chain, agentId) with reg_ts. alive: 1/0 per (chain, agentId)."""
    reg = ag["reg_ts"]
    lab = pd.DataFrame(index=ag.index)
    lab["eligible"] = (reg + LABEL[1] * 86400 <= data_end).astype(int)
    lab = lab.join(window_counts(ev, reg, 0, WINDOW, "early")).join(
        window_counts(ev, reg, LABEL[0], LABEL[1], "label"))
    cnt = [c for c in lab.columns if c.startswith(("early_", "label_"))]
    lab[cnt] = lab[cnt].fillna(0)
    lab["early_cp_scaled"] = lab["early_cp"] * (LABEL[1] - LABEL[0]) / WINDOW
    lab["alive_now"] = alive.reindex(lab.index).fillna(0).astype(int)
    lab["y_sustained"] = sustained_at(lab, REF_CP, REF_REL).astype(int)
    lab["y_sustained_alive"] = (lab["y_sustained"] * lab["alive_now"]).astype(int)
    lab["y_retained"] = sustained_at(lab, 1, REF_REL).astype(int)
    lab["y_soft"] = soft_label(lab)
    lab["y_log_cp"] = np.log1p(lab["label_cp"])
    lab["y_tier"] = success_tier(lab)
    lab.loc[lab["eligible"] == 0, ["y_sustained", "y_sustained_alive", "y_retained", "y_soft", "y_log_cp",
                                   "y_tier"]] = np.nan
    return lab
