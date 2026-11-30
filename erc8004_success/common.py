"""Shared helpers: Blockscout log client (paged, resumable), ABI decoding, IO."""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.parse
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from config import DATA, OUT

UA = {"User-Agent": "Mozilla/5.0 (compatible; dapp-research-erc8004/0.2)", "Accept": "application/json"}
PAGE = 1000  # Blockscout returns at most 1,000 logs per getLogs call


def chain_dir(chain: str) -> Path:
    d = DATA / chain
    d.mkdir(parents=True, exist_ok=True)
    return d


def out_dir() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT


# ---------------------------------------------------------------------------
# JSON-RPC
# ---------------------------------------------------------------------------
def rpc(url: str, method: str, params: list, tries: int = 8):
    """(result, error). Transport failures are retried; JSON-RPC errors are returned."""
    for i in range(tries):
        try:
            r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              headers={**UA, "Content-Type": "application/json"}, timeout=90)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 * (i + 1))
                continue
            j = r.json()
            if "error" in j:
                return None, j["error"]
            return j["result"], None
        except (requests.RequestException, ValueError):
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"RPC failed: {method} {params}")


def rpc_logs(url: str, flt: dict, lo: int, hi: int) -> list[dict]:
    """eth_getLogs over [lo, hi], halving the range whenever the node refuses it."""
    res, err = rpc(url, "eth_getLogs", [{**flt, "fromBlock": hex(lo), "toBlock": hex(hi)}])
    if err is None:
        return res
    if hi <= lo:
        raise RuntimeError(f"cannot split further at {lo}: {err}")
    mid = (lo + hi) // 2
    return rpc_logs(url, flt, lo, mid) + rpc_logs(url, flt, mid + 1, hi)


# ---------------------------------------------------------------------------
# Blockscout (Etherscan-compatible) API
# ---------------------------------------------------------------------------
def bs_get(api: str, params: dict, tries: int = 8) -> dict:
    for i in range(tries):
        try:
            r = requests.get(api, params=params, headers=UA, timeout=120)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(3 * (i + 1))
                continue
            return r.json()
        except (requests.RequestException, ValueError):
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"Blockscout failed: {params}")


def latest_block(api: str) -> int:
    j = bs_get(api, {"module": "block", "action": "eth_block_number"})
    return int(j["result"], 16)


def get_logs(api: str, address: str, topic0: str, lo: int, hi: int, extra: dict | None = None,
             on_page=None) -> list[dict]:
    """All logs for (address, topic0) in [lo, hi]. Pages by moving fromBlock to the last block
    seen; the overlap is removed by (tx, logIndex)."""
    out, seen = [], set()
    frm = lo
    while frm <= hi:
        p = {"module": "logs", "action": "getLogs", "fromBlock": frm, "toBlock": hi,
             "address": address, "topic0": topic0, **(extra or {})}
        j = bs_get(api, p)
        res = j.get("result") or []
        if not isinstance(res, list):
            raise RuntimeError(f"Blockscout error: {j}")
        new = [l for l in res if (l["transactionHash"], l["logIndex"]) not in seen]
        for l in new:
            seen.add((l["transactionHash"], l["logIndex"]))
        out.extend(new)
        if on_page:
            on_page(new, frm)
        if len(res) < PAGE:
            break
        last = int(res[-1]["blockNumber"], 16)
        if last == frm and not new:
            raise RuntimeError(f"> {PAGE} logs in block {frm}; needs page-based paging")
        frm = last
    return out


# ---------------------------------------------------------------------------
# ABI decoding (same minimal decoder as erc8004_pilot/extract_events.py)
# ---------------------------------------------------------------------------
def words(data: str) -> list[str]:
    d = data[2:]
    return [d[i:i + 64] for i in range(0, len(d), 64)]


def u(w: str) -> int:
    return int(w, 16)


def i128(w: str) -> int:
    v = int(w, 16)
    return v - (1 << 256) if v >= 1 << 255 else v


def addr(topic: str | None) -> str | None:
    return None if topic is None else "0x" + topic[-40:].lower()


def dyn_bytes(data: str, head_index: int) -> bytes:
    d = data[2:]
    off = u(d[head_index * 64:(head_index + 1) * 64]) * 2
    n = u(d[off:off + 64])
    return bytes.fromhex(d[off + 64:off + 64 + 2 * n])


def dyn_string(data: str, head_index: int) -> str:
    return dyn_bytes(data, head_index).decode("utf-8", errors="replace")


def base_fields(l: dict) -> dict:
    ts = l.get("blockTimestamp") or l.get("timeStamp")
    return {"block": int(l["blockNumber"], 16), "ts": int(ts, 16) if ts else None,
            "tx": l["transactionHash"], "log_index": int(l["logIndex"], 16)}


def decode(event: str, l: dict) -> dict:
    t, d = l["topics"], l["data"]
    b = base_fields(l)
    if event == "Registered":
        return {"agentId": u(t[1][2:]), "owner": addr(t[2]), "agentURI": dyn_string(d, 0), **b}
    if event == "Transfer":
        return {"agentId": u(t[3][2:]), "from": addr(t[1]), "to": addr(t[2]), **b}
    if event == "URIUpdated":
        return {"agentId": u(t[1][2:]), "updatedBy": addr(t[2]), "newURI": dyn_string(d, 0), **b}
    if event == "MetadataSet":
        key = dyn_string(d, 0)
        val = dyn_bytes(d, 1)
        if key == "agentWallet" and len(val) in (20, 32):
            v = "0x" + val[-20:].hex()
        else:
            v = val.decode("utf-8", errors="replace")[:500]
        return {"agentId": u(t[1][2:]), "key": key, "value": v, **b}
    if event == "NewFeedback":
        w = words(d)
        return {"agentId": u(t[1][2:]), "client": addr(t[2]), "feedbackIndex": u(w[0]),
                "value": i128(w[1]), "valueDecimals": u(w[2]),
                "tag1": dyn_string(d, 3), "tag2": dyn_string(d, 4), "endpoint": dyn_string(d, 5),
                "feedbackURI": dyn_string(d, 6), "feedbackHash": "0x" + w[7], **b}
    if event == "FeedbackRevoked":
        return {"agentId": u(t[1][2:]), "client": addr(t[2]), "feedbackIndex": u(t[3][2:]), **b}
    if event == "ResponseAppended":
        w = words(d)
        return {"agentId": u(t[1][2:]), "client": addr(t[2]), "responder": addr(t[3]),
                "feedbackIndex": u(w[0]), "responseURI": dyn_string(d, 1), **b}
    if event == "ValidationRequest":
        return {"validator": addr(t[1]), "agentId": u(t[2][2:]), "requestHash": t[3],
                "requestURI": dyn_string(d, 0), **b}
    if event == "ValidationResponse":
        w = words(d)
        return {"validator": addr(t[1]), "agentId": u(t[2][2:]), "requestHash": t[3],
                "response": u(w[0]), "tag": dyn_string(d, 3), **b}
    raise ValueError(event)


# ---------------------------------------------------------------------------
# Registration files
# ---------------------------------------------------------------------------
def uri_scheme(uri) -> str:
    if not isinstance(uri, str) or not uri.strip():
        return "empty"
    s = uri.strip().lower()
    for p in ("ipfs://", "https://", "http://", "data:", "ar://"):
        if s.startswith(p):
            return p.rstrip(":/")
    return "other"


def decode_data_uri(uri: str) -> bytes | None:
    head, _, body = uri.strip().partition(",")
    try:
        return base64.b64decode(body) if ";base64" in head else urllib.parse.unquote(body).encode()
    except Exception:
        return None


def parse_registration(raw: bytes | str | None) -> dict:
    """Registration-v1 fields used as features or for deduplication (untrusted, agent-supplied)."""
    if raw is None:
        return {"json_ok": False}
    try:
        j = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8", errors="replace"))
    except Exception:
        return {"json_ok": False}
    if not isinstance(j, dict):
        return {"json_ok": False}
    services = j.get("services") or j.get("endpoints") or []
    services = [s for s in services if isinstance(s, dict)] if isinstance(services, list) else []
    eps = [s for s in services if s.get("endpoint")]
    names = [str(s.get("name", "")).strip().lower() for s in eps]
    wallets = sorted({m.group(1).lower() for s in services
                      for m in [re.search(r"eip155:\d+:(0x[0-9a-fA-F]{40})", str(s.get("endpoint", "")))] if m})
    regs = j.get("registrations") or []
    trust = j.get("supportedTrust") or j.get("supportedTrusts") or []
    desc = str(j.get("description") or "")
    return {
        "json_ok": True,
        "schema_type": "eip-8004#registration" in str(j.get("type", "")).lower(),
        "name": str(j.get("name") or "")[:200],
        "description": desc[:2000],
        "desc_len": len(desc),
        "has_image": bool(j.get("image")),
        "n_services": len(eps),
        "has_mcp": int("mcp" in names),
        "has_a2a": int("a2a" in names),
        "has_web": int(any(n in ("web", "website", "http", "https") for n in names)),
        "has_oasf": int("oasf" in names),
        "has_ens": int(any(n in ("ens", "did") for n in names)),
        "x402": int(bool(j.get("x402Support") or j.get("x402support"))),
        "active_flag": j.get("active"),
        "n_registrations": len(regs) if isinstance(regs, list) else 0,
        "n_trust": len(trust) if isinstance(trust, list) else 0,
        "endpoints": "|".join(f"{n}={s.get('endpoint')}" for n, s in zip(names, eps))[:2000],
        "file_wallets": "|".join(wallets),
        "_regs": regs if isinstance(regs, list) else [],
    }


def self_reference(regs: list, agent_id: int, chain_id: int) -> int:
    """registrations[] names this agentId on this chain's Identity Registry."""
    for r in regs:
        if not isinstance(r, dict):
            continue
        if str(r.get("agentId")) == str(agent_id) and str(chain_id) in str(r.get("agentRegistry", "")):
            return 1
    return 0


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------
def gini(x) -> float:
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())) if n and x.sum() else np.nan


def trigrams(text: str) -> set:
    w = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {" ".join(w[i:i + 3]) for i in range(max(1, len(w) - 2))} if w else set()


def to_dt(ts) -> pd.Series:
    return pd.to_datetime(ts, unit="s")
