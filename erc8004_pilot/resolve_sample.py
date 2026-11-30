"""ERC-8004 pilot, step 3: how many registration files can actually be resolved and parsed?

Samples agents with a non-empty agentURI (stratified by scheme), resolves the URI
(ipfs:// via public gateways, https://, data: base64/JSON), and checks it against the
registration-v1 schema: valid JSON, `type`, `name`, `services` with at least one endpoint.

Caveat for modelling: HTTP files are mutable. Fetching today gives today's file, not the
file as of the feature window, so HTTP-file features need snapshots taken at the time
(IPFS CIDs are immutable and safe).

  python erc8004_pilot/resolve_sample.py --n 400
"""
from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

PKG = Path(__file__).resolve().parent
DATA, OUT = PKG / "data", PKG / "results"
GATEWAYS = ["https://ipfs.io/ipfs/", "https://dweb.link/ipfs/"]
UA = {"User-Agent": "Mozilla/5.0 (compatible; dapp-research-erc8004-pilot/0.1)"}
TIMEOUT = 15


def scheme(uri):
    u = str(uri).strip().lower()
    for p in ("ipfs://", "https://", "http://", "data:"):
        if u.startswith(p):
            return p.rstrip(":/")
    return "other"


def fetch(uri: str):
    u = uri.strip()
    try:
        if u.lower().startswith("data:"):
            head, _, body = u.partition(",")
            raw = base64.b64decode(body) if ";base64" in head else urllib.parse.unquote(body).encode()
            return "ok", raw
        if u.lower().startswith("ipfs://"):
            cid = u[7:].lstrip("/").removeprefix("ipfs/")
            last = "ipfs_fail"
            for g in GATEWAYS:
                try:
                    r = requests.get(g + cid, headers=UA, timeout=TIMEOUT)
                    if r.status_code == 200:
                        return "ok", r.content
                    last = f"http_{r.status_code}"
                except requests.RequestException:
                    last = "timeout"
            return last, b""
        if u.lower().startswith(("http://", "https://")):
            r = requests.get(u, headers=UA, timeout=TIMEOUT)
            return ("ok" if r.status_code == 200 else f"http_{r.status_code}"), r.content
    except requests.RequestException:
        return "timeout", b""
    except Exception:
        return "decode_error", b""
    return "unsupported", b""


def check(raw: bytes) -> dict:
    try:
        j = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:
        return {"json": False}
    if not isinstance(j, dict):
        return {"json": True, "schema_type": False}
    services = j.get("services") or j.get("endpoints") or []
    eps = [s for s in services if isinstance(s, dict) and s.get("endpoint")] if isinstance(services, list) else []
    names = sorted({str(s.get("name", "")).lower() for s in eps})
    return {"json": True,
            "schema_type": "eip-8004#registration" in str(j.get("type", "")),
            "has_name": bool(j.get("name")), "n_services": len(eps), "services": "|".join(names),
            "x402": bool(j.get("x402Support") or j.get("x402support")), "active": j.get("active")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    args = ap.parse_args()
    reg = pd.read_csv(DATA / "registered.csv").drop_duplicates("agentId")
    uu = pd.read_csv(DATA / "uri_updates.csv")
    latest = uu.sort_values("block").groupby("agentId")["newURI"].last()
    reg["uri"] = reg["agentId"].map(latest).fillna(reg["agentURI"])
    reg = reg[reg["uri"].fillna("").str.strip() != ""].copy()
    reg["scheme"] = reg["uri"].map(scheme)
    share = reg["scheme"].value_counts(normalize=True)
    per = {s: max(20, int(args.n * p)) for s, p in share.items()}
    sample = pd.concat([g.sample(min(len(g), per[s]), random_state=0) for s, g in reg.groupby("scheme")])
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(fetch, sample["uri"]))
    rows = []
    for (st, raw), (_, r) in zip(res, sample.iterrows()):
        rows.append({"agentId": r["agentId"], "scheme": r["scheme"], "status": st, **(check(raw) if st == "ok" else {})})
    d = pd.DataFrame(rows)
    d["valid_v1"] = d.get("schema_type", False).fillna(False) & (d.get("n_services", 0).fillna(0) > 0)
    d.to_csv(OUT / "registration_file_sample.csv", index=False)
    summ = d.groupby("scheme").agg(n=("agentId", "size"), fetched=("status", lambda s: (s == "ok").mean()),
                                   json=("json", lambda s: s.fillna(False).mean()),
                                   valid_v1_with_service=("valid_v1", "mean"))
    w = share.reindex(summ.index)
    overall = (summ[["fetched", "json", "valid_v1_with_service"]].mul(w, axis=0).sum() / w.sum()).round(3)
    summ.to_csv(OUT / "registration_file_summary.csv")
    print(f"resolved {len(d)} URIs in {time.time() - t0:.0f}s")
    print(summ.round(3).to_string())
    print("weighted by scheme share among agents with a URI:", overall.to_dict())
    print("services seen:", d["services"].dropna().str.split("|").explode().value_counts().head(10).to_dict())
    print("x402Support true among valid:", float(d.loc[d["valid_v1"], "x402"].mean()) if d["valid_v1"].any() else None)


if __name__ == "__main__":
    main()
