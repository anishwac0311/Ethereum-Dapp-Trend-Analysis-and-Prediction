"""Step 2: the agent table, and the registration file each agent pointed to at the end of
its feature window.

  * URI as of day WINDOW = the Registered URI, or the last URIUpdated before then.
  * data: URIs are decoded locally; ipfs:// CIDs are immutable. Both give the exact file
    as of the window (asof_exact = 1).
  * https:// files are mutable, so fetching today returns today's file (asof_exact = 0).
    Run this step on a schedule and keep the snapshots to remove that gap for new cohorts.
  * Template platforms host thousands of near-identical files. At most CAP_PER_HOST URIs
    are fetched per https host (picked by a stable hash); the rest take the structural
    fields of a fetched sibling on the same host (file_imputed = 1). Up to CAP_IPFS IPFS
    CIDs are fetched; the rest stay not_fetched.

Writes data/<chain>/agents.csv and data/<chain>/files/fetch_<date>.csv (raw fetch log).

  python erc8004_success/collect_files.py --chain base eth
"""
from __future__ import annotations

import argparse
import hashlib
import pickle
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

from common import UA, chain_dir, decode_data_uri, parse_registration, self_reference, uri_scheme
from config import CHAINS, REG_CUTOFF, WINDOW

CAP_PER_HOST = 200
CAP_IPFS = 1500
IPFS_WORKERS = 6
PERMANENT = {"ok", "http_400", "http_404", "http_410", "unsupported"}  # cached; others are retried
TIMEOUT = 8
MAX_BYTES = 512_000
# Benchmarked 2026-11-29: ipfs.io, dweb.link, w3s.link and nftstorage.link answer 403,
# Pinata 429, others time out. These two return files in < 1 s.
GATEWAYS = ["https://ipfs.filebase.io/ipfs/", "https://gw.ipfs-lens.dev/ipfs/"]
# Only structural fields are imputed from a host sibling. Name, description, endpoints and
# wallets are agent-specific; copying them would merge distinct agents in dedup.py.
FILE_COLS = ["json_ok", "schema_type", "desc_len", "has_image", "n_services", "has_mcp", "has_a2a",
             "has_web", "has_oasf", "has_ens", "x402", "active_flag", "n_registrations", "n_trust"]


def host_of(uri: str) -> str:
    s = uri_scheme(uri)
    if s in ("https", "http"):
        return urllib.parse.urlsplit(uri.strip()).netloc.lower()
    return s


def stable_rank(x) -> int:
    return int(hashlib.md5(str(x).encode()).hexdigest()[:8], 16)


def fetch(uri: str) -> tuple[str, bytes | None]:
    u = uri.strip()
    try:
        if u.lower().startswith("ipfs://"):
            cid = u[7:].lstrip("/").removeprefix("ipfs/")
            last = "ipfs_fail"
            start = stable_rank(cid) % len(GATEWAYS)
            for k in range(len(GATEWAYS)):
                g = GATEWAYS[(start + k) % len(GATEWAYS)]
                try:
                    r = requests.get(g + cid, headers=UA, timeout=TIMEOUT, stream=True)
                    if r.status_code == 200:
                        return "ok", r.raw.read(MAX_BYTES, decode_content=True)
                    last = f"http_{r.status_code}"
                    if r.status_code == 429:
                        time.sleep(1)
                    elif r.status_code in (400, 410, 422):
                        break
                except requests.RequestException:
                    last = "timeout"
            return last, None
        if u.lower().startswith(("http://", "https://")):
            r = requests.get(u, headers=UA, timeout=TIMEOUT, stream=True, allow_redirects=True)
            if r.status_code != 200:
                return f"http_{r.status_code}", None
            return "ok", r.raw.read(MAX_BYTES, decode_content=True)
    except requests.RequestException:
        return "timeout", None
    except Exception:
        return "error", None
    return "unsupported", None


def agent_table(chain: str) -> pd.DataFrame:
    d = chain_dir(chain)
    reg = pd.read_csv(d / "registered.csv", low_memory=False).drop_duplicates("agentId")
    reg = reg[pd.to_datetime(reg["ts"], unit="s") <= pd.Timestamp(REG_CUTOFF) + pd.Timedelta(days=1)]
    reg = reg.rename(columns={"ts": "reg_ts", "block": "reg_block", "tx": "reg_tx", "agentURI": "uri_reg"})
    reg["batch_size"] = reg.groupby("reg_tx")["agentId"].transform("size")
    uu = pd.read_csv(d / "uri_updates.csv", low_memory=False) if (d / "uri_updates.csv").exists() else \
        pd.DataFrame(columns=["agentId", "newURI", "ts"])
    uu = uu.merge(reg[["agentId", "reg_ts"]], on="agentId")
    uu = uu[uu["ts"] < uu["reg_ts"] + WINDOW * 86400].sort_values("ts")
    last = uu.groupby("agentId")["newURI"].last()
    reg["uri_asof"] = reg["agentId"].map(last).fillna(reg["uri_reg"]).fillna("")
    reg["scheme"] = reg["uri_asof"].map(uri_scheme)
    reg["chain"] = chain
    return reg[["chain", "agentId", "owner", "reg_ts", "reg_block", "reg_tx", "batch_size",
                "uri_reg", "uri_asof", "scheme"]].reset_index(drop=True)


def run_chain(chain: str, workers: int) -> None:
    cid = CHAINS[chain]["chain_id"]
    ag = agent_table(chain)
    ag["host"] = ag["uri_asof"].map(host_of)
    remote = ag[ag["scheme"].isin(["https", "http", "ipfs"])].copy()
    remote["rank"] = remote["uri_asof"].map(stable_rank)
    uniq = remote.drop_duplicates("uri_asof").sort_values("rank")
    uris = pd.concat([uniq[uniq["scheme"] != "ipfs"].groupby("host").head(CAP_PER_HOST),
                      uniq[uniq["scheme"] == "ipfs"].head(CAP_IPFS)])["uri_asof"].tolist()
    print(f"{chain}: {len(ag):,} agents; {ag['scheme'].eq('data').sum():,} data: URIs decoded locally; "
          f"fetching {len(uris):,} of {remote['uri_asof'].nunique():,} distinct remote URIs", flush=True)

    fdir = chain_dir(chain) / "files"
    fdir.mkdir(exist_ok=True)
    cache_p = fdir / "cache.pkl"
    today = str(pd.Timestamp.now("UTC").date())
    cache = pickle.loads(cache_p.read_bytes()) if cache_p.exists() else {}
    # IPFS content is immutable; https files are mutable, so they are reused only on the same day
    cache = {k: v for k, v in cache.items() if uri_scheme(k) == "ipfs" or v[2] == today}
    todo = [x for x in uris if x not in cache]
    t0 = time.time()
    web = [x for x in todo if uri_scheme(x) != "ipfs"]
    ipfs = [x for x in todo if uri_scheme(x) == "ipfs"]
    with ThreadPoolExecutor(workers) as ex, ThreadPoolExecutor(IPFS_WORKERS) as ex_ipfs:
        f_web, f_ipfs = ex.map(fetch, web), ex_ipfs.map(fetch, ipfs)
        fresh = {**dict(zip(web, f_web)), **dict(zip(ipfs, f_ipfs))}
    print(f"  fetched {len(todo):,} new ({len(uris) - len(todo):,} cached) in {time.time() - t0:.0f}s", flush=True)
    cache.update({k: (*v, today) for k, v in fresh.items() if v[0] in PERMANENT})
    cache_p.write_bytes(pickle.dumps(cache))
    res = {x: cache[x][:2] if x in cache else fresh[x] for x in uris}
    pd.DataFrame([{"uri": k, "status": v[0], "bytes": len(v[1] or b"")} for k, v in res.items()]) \
        .assign(fetched_at=pd.Timestamp.now("UTC").isoformat()) \
        .to_csv(fdir / f"fetch_{pd.Timestamp.now('UTC').date()}.csv", index=False)

    rows = []
    for r in ag.itertuples():
        s = r.scheme
        if s == "data":
            status, raw = "ok", decode_data_uri(r.uri_asof)
        elif r.uri_asof in res:
            status, raw = res[r.uri_asof]
        else:
            status, raw = ("not_fetched", None) if s in ("https", "http", "ipfs") else ("no_uri", None)
        p = parse_registration(raw) if status == "ok" else {"json_ok": False}
        p["self_ref"] = self_reference(p.pop("_regs", []), r.agentId, cid)
        rows.append({"fetch_status": status, **p})
    f = pd.DataFrame(rows, index=ag.index)
    ag = pd.concat([ag, f], axis=1)
    ag["asof_exact"] = ag["scheme"].isin(["data", "ipfs"]).astype(int)

    # host-sibling imputation for template hosts beyond the per-host cap (not IPFS: every
    # CID is its own file)
    miss = ag["fetch_status"].eq("not_fetched") & ag["scheme"].isin(["https", "http"])
    ok = ag[ag["fetch_status"].eq("ok") & ag["json_ok"].astype(bool)]
    sib = ok.groupby("host").head(1).set_index("host")
    imp = miss & ag["host"].isin(sib.index)
    for c in FILE_COLS:
        if c in sib.columns:
            ag.loc[imp, c] = ag.loc[imp, "host"].map(sib[c]).values
    ag["file_imputed"] = imp.astype(int)
    for c in ["json_ok", "schema_type"]:
        ag[c] = ag[c].fillna(False).astype(bool).astype(int)
    for c in ["n_services", "has_mcp", "has_a2a", "has_web", "has_oasf", "has_ens", "x402",
              "has_image", "n_registrations", "n_trust", "desc_len", "self_ref"]:
        ag[c] = pd.to_numeric(ag[c], errors="coerce").fillna(0).astype(int)
    ag["deployed"] = ((ag["json_ok"] == 1) & (ag["n_services"] > 0)).astype(int)
    ag.to_csv(chain_dir(chain) / "agents.csv", index=False)
    print(ag.groupby("scheme")[["json_ok", "schema_type", "deployed", "file_imputed"]].mean().round(3).to_string())
    print(f"  deployed (valid file with a service) as of day {WINDOW}: {ag['deployed'].mean():.1%}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", nargs="+", default=["base", "eth"], choices=list(CHAINS))
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()
    for c in args.chain:
        run_chain(c, args.workers)


if __name__ == "__main__":
    main()
