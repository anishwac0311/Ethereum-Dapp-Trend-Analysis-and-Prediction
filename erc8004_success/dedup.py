"""Operators and duplicate clusters (the agent analogue of the DApp parent_protocol).

operator_id  agents linked by the same owner address (on any chain) or the same MCP / A2A
             endpoint host. Every agent on one host counts as one operator, as in the
             lcas census. Folds and the bootstrap are grouped by operator, so copies of
             one operator never sit on both sides of a split.
dup_id       copies of one agent: the same owner with the same URI, the same declared
             endpoint, the same name + description, or word-trigram Jaccard >= DUP_JACCARD
             on name + description within an operator. One representative per cluster
             (the earliest registration) is modelled; the rest are counted as copies.
"""
from __future__ import annotations

import re
import urllib.parse

import numpy as np
import pandas as pd

from common import trigrams
from config import DUP_JACCARD

GENERIC_HOSTS = {"github.com", "raw.githubusercontent.com", "gist.github.com", "x.com", "twitter.com",
                 "t.me", "discord.gg", "discord.com", "linktr.ee", "ipfs.io", "gateway.pinata.cloud",
                 "huggingface.co", "medium.com", "youtube.com", "www.youtube.com", "docs.google.com",
                 "example.com", "localhost"}
MAX_PAIRWISE = 1500


class DSU:
    def __init__(self, n: int):
        self.p = np.arange(n)

    def find(self, a: int) -> int:
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)

    def link_groups(self, keys: pd.Series) -> None:
        for _, idx in keys.dropna().groupby(keys.dropna()).groups.items():
            idx = list(idx)
            for j in idx[1:]:
                self.union(idx[0], j)


def _hosts(endpoints: str) -> list[str]:
    out = []
    for item in str(endpoints or "").split("|"):
        name, _, url = item.partition("=")
        if name in ("mcp", "a2a") and url.startswith("http"):
            h = urllib.parse.urlsplit(url).netloc.lower().split(":")[0]
            if h and h not in GENERIC_HOSTS:
                out.append(h)
    return out


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def assign(ag: pd.DataFrame) -> pd.DataFrame:
    """Adds operator_id, dup_id, is_rep, n_copies. `ag` must have a 0..n-1 index."""
    ag = ag.reset_index(drop=True)
    n = len(ag)

    op = DSU(n)
    op.link_groups(ag["owner"].str.lower())
    host = ag["endpoints"].map(_hosts)
    ex = host.explode().dropna()
    op.link_groups(pd.Series(ex.values, index=ex.index))
    ag["operator_id"] = [f"op{op.find(i)}" for i in range(n)]

    dup = DSU(n)
    dup.link_groups(ag["owner"].str.lower() + "|" + ag["chain"] + "|" + ag["uri_asof"].fillna("").map(_norm))
    eps = ag["endpoints"].fillna("").map(lambda s: "|".join(sorted(x for x in s.split("|") if x.startswith(("mcp=", "a2a=")))))
    dup.link_groups(eps.where(eps != ""))
    text = (ag["name"].map(_norm) + " || " + ag["description"].map(_norm).str[:300])
    dup.link_groups(text.where(ag["name"].fillna("").str.strip() != ""))
    for _, idx in ag.groupby("operator_id").groups.items():
        idx = [i for i in idx if str(ag.at[i, "name"] or "").strip()]
        if not 1 < len(idx) <= MAX_PAIRWISE:
            continue
        tg = {i: trigrams(f"{ag.at[i, 'name']} {ag.at[i, 'description']}") for i in idx}
        for a_i, a in enumerate(idx):
            for b in idx[a_i + 1:]:
                if dup.find(a) == dup.find(b):
                    continue
                ta, tb = tg[a], tg[b]
                if ta and tb and len(ta & tb) / len(ta | tb) >= DUP_JACCARD:
                    dup.union(a, b)
    ag["dup_id"] = [f"d{dup.find(i)}" for i in range(n)]
    first = ag.sort_values(["reg_ts", "chain", "agentId"]).drop_duplicates("dup_id")
    ag["is_rep"] = ag.index.isin(first.index).astype(int)
    ag["n_copies"] = ag.groupby("dup_id")["agentId"].transform("size")
    return ag
