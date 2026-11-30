"""Which feedback counts as a genuine counterparty? (Sybil screening of NewFeedback rows.)

The registry is permissionless and fresh wallets are free; on Base 90.6% of reviewers sit
in shared-funder Sybil clusters (Xiong et al. 2026) and 0.14% of feedback rows tie back
to a paid job (Onchain Agent Intel, Nov 2026). Raw counts are therefore never used. A row
is genuine only if none of these flags fire:

  revoked        FeedbackRevoked for the same (agent, client, index)
  bulk           client rated >= BULK_AGENTS agents: liveness monitors, scorecard bots
                 (the pilot's bulk-rater rule; the DApp analogue is the heavy-wallet filter)
  template       automated writer: >= TEMPLATE_MIN_RECORDS records with an effective number
                 of (value, tag1, tag2) templates <= TEMPLATE_MAX_EFF. Covers queue sweeps
                 over many agents and single-target farms (e.g. "miner-vouch" wallets that
                 wrote ~390k identical records to one Base coordinator agent)
  own_operator   client owns an agent of the rated agent's operator (self-review through a
                 second wallet of the same owner set)
  ring           client owns an agent, and the client's operator and the rated operator sit
                 in one community of operators that rate each other (mutual-rating edges,
                 connected components). Catches round-robin rings of fresh owners, e.g. a
                 batch of ~20 Base agents registered within 30 minutes that rate each other
  lockstep       client rated >= LOCKSTEP_MIN_AGENTS agents of one lockstep component:
                 agents linked when they share >= LOCKSTEP_MIN_SHARED clients and their client
                 sets have Jaccard >= LOCKSTEP_JACCARD. Catches the same rings when the raters
                 are fresh wallets or owners the ring never rates back
  cohort         fleet farms: clients are grouped into debut cohorts (first feedback in the
                 same COHORT_WINDOW_MIN bucket, two offset bucketings); an agent rated by
                 >= COHORT_MIN_CLIENTS members of one cohort is farmed, and the flag fires when
                 a cohort farms >= COHORT_MIN_AGENTS agents. Catches ~24 wallets that debuted
                 within 15 minutes and spread metric-style ratings over a 125-agent fleet
  burst          one-shot clients (one record ever) landing on one agent in groups of
                 >= BURST_MIN_CLIENTS within BURST_HOURS (fresh-wallet farms)

Not yet done (next step): shared first-funder clustering of reviewers, which needs each
reviewer's first incoming native transfer (one explorer call per reviewer).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from itertools import combinations

from config import (BULK_AGENTS, BURST_HOURS, BURST_MIN_CLIENTS, COHORT_WINDOW_MIN,
                    COHORT_MIN_AGENTS, COHORT_MIN_CLIENTS, LOCKSTEP_JACCARD,
                    LOCKSTEP_MIN_AGENTS, LOCKSTEP_MIN_SHARED, TEMPLATE_MAX_EFF,
                    TEMPLATE_MIN_RECORDS)

FLAGS = ["revoked", "bulk", "template", "own_operator", "ring", "lockstep", "cohort", "burst"]


def _cohort(fb: pd.DataFrame) -> pd.Series:
    first = fb.groupby("client")["ts"].min()
    width = COHORT_WINDOW_MIN * 60
    out = np.zeros(len(fb), dtype=int)
    for offset in (0, width // 2):
        d = fb.assign(g=fb["client"].map((first + offset) // width))
        per = d.groupby(["g", "akey"])["client"].nunique()
        farmed = per[per >= COHORT_MIN_CLIENTS].reset_index()
        farmed = farmed[farmed["g"].map(farmed.groupby("g").size()) >= COHORT_MIN_AGENTS]
        bad = set(zip(farmed["g"], farmed["akey"]))
        out |= np.fromiter(((g, k) in bad for g, k in zip(d["g"], d["akey"])), dtype=bool, count=len(d))
    return pd.Series(out, index=fb.index)


class _DSU:
    def __init__(self):
        self.p: dict = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _lockstep(fb: pd.DataFrame) -> pd.Series:
    pool = fb[(fb["bulk"] == 0) & (fb["template"] == 0)][["client", "akey"]].drop_duplicates()
    per_agent = pool.groupby("akey")["client"].agg(set)
    per_agent = per_agent[per_agent.map(len) >= LOCKSTEP_MIN_SHARED]
    pool = pool[pool["akey"].isin(per_agent.index)]
    shared: dict[tuple, int] = {}
    for _, ks in pool.groupby("client")["akey"]:
        ks = sorted(ks)
        if len(ks) < 2:
            continue
        for a, b in combinations(ks, 2):
            shared[(a, b)] = shared.get((a, b), 0) + 1
    dsu = _DSU()
    for (a, b), s in shared.items():
        if s >= LOCKSTEP_MIN_SHARED and s / len(per_agent[a] | per_agent[b]) >= LOCKSTEP_JACCARD:
            dsu.union(a, b)
    comp = pd.Series({k: dsu.find(k) for k in dsu.p})
    if comp.empty:
        return pd.Series(0, index=fb.index)
    comp = comp[comp.map(comp.value_counts()) >= LOCKSTEP_MIN_AGENTS]
    c = fb["akey"].map(comp)
    hits = fb.assign(c=c).dropna(subset=["c"]).groupby(["client", "c"])["akey"].nunique()
    bad = set(hits[hits >= LOCKSTEP_MIN_AGENTS].index)
    return pd.Series([int((cl, cc) in bad) for cl, cc in zip(fb["client"], c)], index=fb.index)


def _eff_templates(g: pd.DataFrame) -> float:
    p = g.value_counts(normalize=True).values
    return float(np.exp(-(p * np.log(p)).sum()))


def screen(fb: pd.DataFrame, revoked: pd.DataFrame, ag: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """fb, revoked: chain-tagged registry rows. ag: agents with operator_id and owner.
    Returns (fb with flag columns + genuine, per-client table)."""
    fb = fb.copy()
    fb["client"] = fb["client"].str.lower()
    key = ["chain", "agentId", "client", "feedbackIndex"]
    rv = revoked.assign(client=revoked["client"].str.lower())[key].drop_duplicates() if len(revoked) else \
        pd.DataFrame(columns=key)
    fb["revoked"] = fb.set_index(key).index.isin(rv.set_index(key).index).astype(int)

    fb["akey"] = fb["chain"] + ":" + fb["agentId"].astype(str)
    cl = fb.groupby("client").agg(n=("akey", "size"), agents=("akey", "nunique"))
    tmpl = fb.assign(t=fb["value"].astype(str) + "|" + fb["valueDecimals"].astype(str) + "|" +
                     fb["tag1"].fillna("") + "|" + fb["tag2"].fillna(""))
    cl["eff_templates"] = tmpl.groupby("client")["t"].agg(_eff_templates)
    cl["bulk"] = (cl["agents"] >= BULK_AGENTS).astype(int)
    cl["template"] = ((cl["n"] >= TEMPLATE_MIN_RECORDS) & (cl["eff_templates"] <= TEMPLATE_MAX_EFF)).astype(int)
    fb = fb.join(cl[["bulk", "template"]], on="client")

    op_of = ag.set_index(["chain", "agentId"])["operator_id"]
    fb["operator_id"] = op_of.reindex(pd.MultiIndex.from_frame(fb[["chain", "agentId"]])).values
    owner_ops = ag.assign(owner=ag["owner"].str.lower()).groupby("owner")["operator_id"].agg(set)
    client_ops = fb["client"].map(owner_ops)
    fb["own_operator"] = [int(isinstance(s, set) and o in s) for s, o in zip(client_ops, fb["operator_id"])]

    pairs = set()
    for s, o in zip(client_ops, fb["operator_id"]):
        if isinstance(s, set):
            for c_op in s:
                if c_op != o:
                    pairs.add((c_op, o))
    dsu = _DSU()
    for a, b in pairs:
        if (b, a) in pairs:
            dsu.union(a, b)
    fb["ring"] = [int(isinstance(s, set) and o in dsu.p and any(c in dsu.p and dsu.find(c) == dsu.find(o)
                                                               for c in s if c != o))
                  for s, o in zip(client_ops, fb["operator_id"])]
    fb["lockstep"] = _lockstep(fb)
    fb["cohort"] = _cohort(fb)

    fb = fb.sort_values("ts")
    one_shot = fb["client"].map(cl["n"]).eq(1)
    fb["burst"] = 0
    win = BURST_HOURS * 3600
    for _, g in fb[one_shot].groupby(["chain", "agentId"]):
        if len(g) < BURST_MIN_CLIENTS:
            continue
        t = g["ts"].values
        lo = np.searchsorted(t, t - win, side="left")
        hi = np.searchsorted(t, t + win, side="right")
        dense = (hi - lo) >= BURST_MIN_CLIENTS
        fb.loc[g.index[dense], "burst"] = 1

    fb["genuine"] = (fb[FLAGS].sum(axis=1) == 0).astype(int)
    # int128 values can exceed int64, so pandas may read them as strings
    fb["v"] = pd.to_numeric(fb["value"], errors="coerce") / 10.0 ** fb["valueDecimals"].clip(0, 18)
    return fb, cl.reset_index()
