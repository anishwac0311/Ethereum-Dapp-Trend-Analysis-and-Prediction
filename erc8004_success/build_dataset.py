"""Step 5: one row per agent with leakage-safe early features and post-window labels.

  dedup.py       operator_id, dup_id, is_rep
  sybil.py       genuine feedback
  payments       x402-verified payers, minus own-operator and bulk payers (test buyers)
  probes         alive_now / uptime from the latest endpoint snapshots (outcome only)
  labels.py      success labels
  features       first WINDOW days only, plus as-of operator context

Writes results/agents_all.csv (every sampled agent), results/dataset.csv (eligible
representatives: the modelling table), results/summary.json and results/funnel.csv.

  python erc8004_success/build_dataset.py
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import dedup
import sybil
from common import chain_dir, gini, out_dir
from config import BULK_AGENTS, CHAINS, LABEL, WINDOW
from labels import build_labels, counterparty_events

FEATURES_FILE = ["has_uri", "uri_https", "uri_ipfs", "uri_data", "asof_exact", "json_ok", "schema_type",
                 "deployed", "n_services", "has_mcp", "has_a2a", "has_web", "has_oasf", "has_ens", "x402",
                 "log_desc_len", "has_image", "self_ref", "multi_chain", "n_trust", "file_imputed"]
FEATURES_IDENTITY = ["uri_updates_w", "metadata_sets_w", "wallet_set_w", "transferred_w"]
FEATURES_OPERATOR = ["log_owner_fleet", "log_batch_size", "log_copies_asof", "log_operator_agents",
                     "operator_prior_used", "log_cohort_regs", "day1", "is_base"]
FEATURES_EARLY = ["early_cp", "early_payers", "early_fb_clients", "log_early_usd", "log_fb_all_w",
                  "log_fb_bulk_w", "fb_pos_share_w", "responses_w", "val_requests_w", "first_cp_day"]
FEATURES = FEATURES_FILE + FEATURES_IDENTITY + FEATURES_OPERATOR + FEATURES_EARLY


def _read(chain: str, name: str) -> pd.DataFrame:
    p = chain_dir(chain) / f"{name}.csv"
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p, low_memory=False)
    df["chain"] = chain
    return df


def load(chains: list[str]) -> dict[str, pd.DataFrame]:
    t = {}
    for name in ["agents", "feedback", "revoked", "responses", "val_requests", "transfers",
                 "uri_updates", "metadata", "payments", "payment_wallets"]:
        parts = [_read(c, name) for c in chains]
        parts = [p for p in parts if len(p)]
        t[name] = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    probes = []
    for c in chains:
        for p in sorted((chain_dir(c) / "probes").glob("probe_*.csv")) if (chain_dir(c) / "probes").exists() else []:
            probes.append(pd.read_csv(p).assign(chain=c, snapshot=p.stem[6:]))
    t["probes"] = pd.concat(probes, ignore_index=True) if probes else pd.DataFrame()
    return t


def data_end(chains: list[str]) -> int:
    ends = []
    for c in chains:
        fb = chain_dir(c) / "extract_meta.json"
        if fb.exists():
            ends.append(pd.Timestamp(json.loads(fb.read_text())["extracted_at"]).timestamp())
    return int(min(ends))


def attribute_payments(t: dict, ag: pd.DataFrame) -> pd.DataFrame:
    pay, pw = t["payments"], t["payment_wallets"]
    cols = ["chain", "agentId", "payer", "ts", "usd"]
    if pay.empty or pw.empty:
        return pd.DataFrame(columns=cols)
    pay = pay[pay["x402"] == 1].copy()
    pay["payer"] = pay["payer"].str.lower()
    bulk = pay.groupby("payer")["wallet"].nunique()
    pay = pay[~pay["payer"].isin(bulk[bulk >= BULK_AGENTS].index)]
    m = pay.merge(pw[["chain", "agentId", "wallet"]], on=["chain", "wallet"])
    m = m.join(ag[["reg_ts", "operator_id"]], on=["chain", "agentId"])
    m = m[m["ts"] >= m["reg_ts"]]
    own = set(zip(ag["operator_id"], ag["owner"].str.lower())) | set(
        zip(pw.join(ag["operator_id"], on=["chain", "agentId"])["operator_id"], pw["wallet"]))
    m = m[[(o, p) not in own for o, p in zip(m["operator_id"], m["payer"])]]
    return m[cols]


def alive_status(t: dict, ag: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    pr = t["probes"]
    if pr.empty:
        z = pd.Series(0, index=ag.index)
        return z, z.astype(float) * np.nan
    rows = []
    for (c, a), eps in ag["endpoints"].fillna("").items():
        for item in eps.split("|"):
            k, _, u = item.partition("=")
            if k in ("mcp", "a2a"):
                rows.append((c, a, k, u.strip()))
    if not rows:
        z = pd.Series(0, index=ag.index)
        return z, z.astype(float) * np.nan
    e = pd.DataFrame(rows, columns=["chain", "agentId", "kind", "url"])
    j = e.merge(pr[["chain", "kind", "url", "ok", "snapshot"]], on=["chain", "kind", "url"])
    per_snap = j.groupby(["chain", "agentId", "snapshot"])["ok"].max().reset_index()
    latest = per_snap["snapshot"].max()
    alive = per_snap[per_snap["snapshot"] == latest].set_index(["chain", "agentId"])["ok"]
    uptime = per_snap.groupby(["chain", "agentId"])["ok"].mean()
    return alive, uptime


def asof_count(keys: pd.Series, ts: pd.Series, t_end: pd.Series) -> np.ndarray:
    """For each row: rows with the same key and ts <= that row's t_end."""
    out = np.zeros(len(keys), dtype=int)
    df = pd.DataFrame({"k": keys.values, "ts": ts.values, "te": t_end.values, "i": np.arange(len(keys))})
    for _, g in df.groupby("k"):
        s = np.sort(g["ts"].values)
        out[g["i"].values] = np.searchsorted(s, g["te"].values, side="right")
    return out


def in_window(df: pd.DataFrame, ag: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    d = df.join(ag["reg_ts"], on=["chain", "agentId"], how="inner")
    age = d["ts"] - d["reg_ts"]
    return d[(age >= 0) & (age < WINDOW * 86400)]


def features(t: dict, ag: pd.DataFrame, fb: pd.DataFrame, ev: pd.DataFrame, lab: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=ag.index)
    t_end = ag["reg_ts"] + WINDOW * 86400

    f["has_uri"] = (ag["scheme"] != "empty").astype(int)
    for s in ("https", "ipfs", "data"):
        f[f"uri_{s}"] = (ag["scheme"] == s).astype(int)
    for c in ["asof_exact", "json_ok", "schema_type", "deployed", "n_services", "has_mcp", "has_a2a", "has_web",
              "has_oasf", "has_ens", "x402", "has_image", "self_ref", "n_trust", "file_imputed"]:
        f[c] = ag[c].fillna(0).astype(int)
    f["log_desc_len"] = np.log1p(ag["desc_len"].fillna(0))
    f["multi_chain"] = (ag["n_registrations"].fillna(0) > 1).astype(int)

    def cnt(df, mask=None):
        d = in_window(df, ag)
        if mask is not None and len(d):
            d = d[mask(d)]
        return d.groupby(["chain", "agentId"]).size().reindex(f.index).fillna(0) if len(d) else 0

    f["uri_updates_w"] = cnt(t["uri_updates"])
    f["metadata_sets_w"] = cnt(t["metadata"])
    if len(t["metadata"]):
        md = t["metadata"].join(ag["owner"], on=["chain", "agentId"])
        md = md[(md["key"] == "agentWallet") & (md["value"].str.lower() != md["owner"].str.lower())]
        f["wallet_set_w"] = (cnt(md) > 0).astype(int)
    else:
        f["wallet_set_w"] = 0
    tr = t["transfers"]
    f["transferred_w"] = (cnt(tr[tr["from"] != "0x" + "0" * 40]) > 0).astype(int) if len(tr) else 0

    owner_key = ag.index.get_level_values("chain") + ":" + ag["owner"].str.lower()
    f["log_owner_fleet"] = np.log1p(asof_count(owner_key, ag["reg_ts"], t_end))
    f["log_operator_agents"] = np.log1p(asof_count(ag["operator_id"], ag["reg_ts"], t_end))
    f["log_copies_asof"] = np.log1p(asof_count(ag["dup_id"], ag["reg_ts"], t_end) - 1)
    f["log_batch_size"] = np.log1p(ag["batch_size"].fillna(1) - 1)
    month = pd.to_datetime(ag["reg_ts"], unit="s").dt.to_period("M").astype(str)
    chain = pd.Series(ag.index.get_level_values("chain"), index=ag.index)
    f["log_cohort_regs"] = np.log1p((chain + month).map((chain + month).value_counts()))
    first_reg = ag.groupby(level="chain")["reg_ts"].transform("min")
    f["day1"] = (ag["reg_ts"] < first_reg + 86400).astype(int)
    f["is_base"] = (chain == "base").astype(int)

    # brand prior: another (non-copy) agent of the same operator already had a genuine
    # counterparty before this agent's window ended
    first_cp = ev.groupby(["chain", "agentId"])["ts"].min()
    fc = ag[["operator_id", "dup_id"]].join(first_cp.rename("first_cp")).dropna(subset=["first_cp"])
    prior = np.zeros(len(ag), dtype=int)
    if len(fc):
        best = fc.sort_values("first_cp").groupby("operator_id")
        top = {o: list(zip(g["first_cp"].values[:2], g["dup_id"].values[:2])) for o, g in best}
        for i, (o, d, te) in enumerate(zip(ag["operator_id"], ag["dup_id"], t_end)):
            for ts, dd in top.get(o, []):
                if dd != d:
                    prior[i] = int(ts < te)
                    break
    f["operator_prior_used"] = prior

    for c in ["early_cp", "early_payers", "early_fb_clients"]:
        f[c] = lab[c]
    f["log_early_usd"] = np.log1p(lab["early_usd"])
    fw = in_window(fb, ag)
    g = fw.groupby(["chain", "agentId"])
    f["log_fb_all_w"] = np.log1p(g.size().reindex(f.index).fillna(0))
    f["log_fb_bulk_w"] = np.log1p(fw[fw["bulk"] == 1].groupby(["chain", "agentId"]).size().reindex(f.index).fillna(0))
    gen = fw[fw["genuine"] == 1]
    f["fb_pos_share_w"] = (gen["v"] > 0).groupby([gen["chain"], gen["agentId"]]).mean().reindex(f.index)
    f["responses_w"] = cnt(t["responses"])
    f["val_requests_w"] = cnt(t["val_requests"])
    evw = in_window(ev, ag)
    fd = ((evw["ts"] - evw["reg_ts"]) / 86400).groupby([evw["chain"], evw["agentId"]]).min()
    f["first_cp_day"] = fd.reindex(f.index).fillna(WINDOW)
    return f


def funnel(ag: pd.DataFrame, lab: pd.DataFrame) -> pd.DataFrame:
    """Where agents drop out, overall and among deduplicated representatives."""
    d = ag.join(lab)
    stages = [("registered", d.index == d.index),
              ("has URI", d["scheme"] != "empty"),
              ("valid JSON file", d["json_ok"] == 1),
              ("declares a service", d["deployed"] == 1),
              ("MCP/A2A answers today", d["alive_now"] == 1),
              ("any genuine counterparty (ever in data)", d["any_cp"] == 1)]
    rows = []
    for chain, g in [("all", d)] + list(d.groupby(level="chain")):
        for name, m in stages:
            m = pd.Series(m, index=d.index).reindex(g.index)
            rows.append({"chain": chain, "stage": name, "agents": int(m.sum()),
                         "representatives": int((m & (g["is_rep"] == 1)).sum()),
                         "operators": int(g.loc[m, "operator_id"].nunique())})
    return pd.DataFrame(rows)


def main() -> None:
    chains = [c for c in CHAINS if (chain_dir(c) / "agents.csv").exists()]
    t = load(chains)
    end = data_end(chains)
    ag = dedup.assign(t["agents"])
    ag = ag.set_index(["chain", "agentId"])
    print(f"chains {chains}; {len(ag):,} agents, {ag['operator_id'].nunique():,} operators, "
          f"{ag['is_rep'].sum():,} representatives; data end {pd.Timestamp(end, unit='s').date()}")

    fb, clients = sybil.screen(t["feedback"], t["revoked"], ag.reset_index())
    pay = attribute_payments(t, ag)
    ev = counterparty_events(fb, pay)
    ev = ev.merge(ag[["reg_ts"]].reset_index(), on=["chain", "agentId"])[ev.columns]
    alive, uptime = alive_status(t, ag)
    lab = build_labels(ag, ev, alive, end)
    lab["uptime"] = uptime.reindex(lab.index)
    lab["any_cp"] = lab.index.isin(ev.set_index(["chain", "agentId"]).index).astype(int)
    f = features(t, ag, fb, ev, lab)

    out = out_dir()
    keep = ["owner", "reg_ts", "operator_id", "dup_id", "is_rep", "n_copies", "name", "scheme", "deployed"]
    full = ag[keep].join(f.drop(columns=["deployed"])).join(lab.drop(columns=[c for c in lab if c in f]))
    full["reg_month"] = pd.to_datetime(full["reg_ts"], unit="s").dt.to_period("M").astype(str)
    op_first = full.groupby("operator_id")["reg_month"].transform("min")
    full["operator_month"] = op_first
    full.to_csv(out / "agents_all.csv")
    ds = full[(full["eligible"] == 1) & (full["is_rep"] == 1)]
    ds.to_csv(out / "dataset.csv")
    fn = funnel(ag, lab)
    fn.to_csv(out / "funnel.csv", index=False)
    clients.sort_values("n", ascending=False).head(50).to_csv(out / "top_clients.csv", index=False)

    flags = {k: float(fb[k].mean()) for k in sybil.FLAGS} if len(fb) else {}
    own = ag.groupby("owner").size()
    S = {
        "chains": chains, "data_end": str(pd.Timestamp(end, unit="s").date()), "window_days": WINDOW,
        "label_days": list(LABEL), "n_agents": len(ag), "n_owners": int(len(own)),
        "owner_gini": gini(own.values), "n_operators": int(ag["operator_id"].nunique()),
        "n_representatives": int(ag["is_rep"].sum()),
        "n_feedback": len(fb), "feedback_genuine_share": float(fb["genuine"].mean()) if len(fb) else None,
        "feedback_flag_share": flags,
        "n_x402_payments_attributed": len(pay), "n_counterparty_events": len(ev),
        "n_eligible_reps": len(ds), "eligible_cohorts": sorted(ds["reg_month"].unique().tolist()),
        "base_rates": {y: float(ds[y].mean()) for y in ["y_sustained", "y_sustained_alive", "y_retained", "y_soft"]},
        "n_pos": {y: int(ds[y].sum()) for y in ["y_sustained", "y_sustained_alive", "y_retained"]},
        "tiers": ds["y_tier"].value_counts().sort_index().to_dict(),
    }
    (out / "summary.json").write_text(json.dumps(S, indent=2, default=str))
    print(json.dumps(S, indent=2, default=str))
    print(fn.to_string(index=False))


if __name__ == "__main__":
    main()
