"""ERC-8004 pilot, step 1: pull Identity + Reputation registry events from Ethereum mainnet.

Uses a public JSON-RPC that allows wide eth_getLogs ranges (results capped at 10k per call;
ranges are split recursively). Only the two registry addresses are queried, so the full
history (Jan 2026 ->) takes minutes, versus ~4.5 min per day to scan the AWS S3 logs.

Outputs (data/):
  registered.csv   agentId, owner, agentURI, block
  transfers.csv    agentId, from, to, block           (mints have from = 0x0)
  uri_updates.csv  agentId, newURI, updatedBy, block
  feedback.csv     agentId, client, feedbackIndex, value, valueDecimals, tag1, tag2,
                   endpoint, feedbackURI, block
  responses.csv   (FeedbackRevoked: 0 events on Ethereum per public audits; not pulled)

  python erc8004_pilot/extract_events.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

RPC = sys.argv[1] if len(sys.argv) > 1 else "https://rpc.mevblocker.io"
IDENTITY = "0x8004A169FB4a3325136EB29fA0ceB6D2e539a432"
REPUTATION = "0x8004BAa17C55a88189AE136b182e5fdA19dE9b63"
START_BLOCK = 24_339_871  # Identity Registry deployment, 2026-01-29
DATA = Path(__file__).resolve().parent / "data"
DATA.mkdir(exist_ok=True)

T = {
    "Registered": "0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a",
    "Transfer": "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef",
    "URIUpdated": "0x3a2c7fffc2cba7582c690e3b82c453ea02a308326a98a3ad7576c606336409fb",
    "NewFeedback": "0x6a4a61743519c9d648a14e6493f47dbe3ff1aa29e7785c96c8326a205e58febc",
    "ResponseAppended": "0xb1c6be0b5b8aef6539e2fac0fd131a2faa7b49edf8e505b5eb0ad487d56051d4",
}
UA = {"Content-Type": "application/json",
      "User-Agent": "Mozilla/5.0 (compatible; dapp-research-erc8004-pilot/0.1)"}


def rpc(method, params, tries=6):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              headers=UA, timeout=90)
            j = r.json()
            if "error" in j:
                return None, j["error"]
            return j["result"], None
        except (requests.RequestException, ValueError):
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"RPC failed: {method}")


def get_logs(address, topic0, lo, hi, out):
    res, err = rpc("eth_getLogs", [{"address": address, "topics": [topic0],
                                     "fromBlock": hex(lo), "toBlock": hex(hi)}])
    if err is not None:
        if hi - lo < 1:
            raise RuntimeError(f"cannot split further: {err}")
        mid = (lo + hi) // 2
        get_logs(address, topic0, lo, mid, out)
        get_logs(address, topic0, mid + 1, hi, out)
        return
    out.extend(res)


def logs_for(address, topic0, latest, step=200_000):
    out = []
    for lo in range(START_BLOCK, latest + 1, step):
        get_logs(address, topic0, lo, min(lo + step - 1, latest), out)
        time.sleep(0.3)
    return out


# --- minimal ABI decoding -------------------------------------------------------------
def words(data):
    d = data[2:]
    return [d[i:i + 64] for i in range(0, len(d), 64)]


def u(w):
    return int(w, 16)


def i128(w):
    v = int(w, 16)
    return v - (1 << 256) if v >= 1 << 255 else v


def addr(topic):
    return "0x" + topic[-40:]


def dyn_string(data, head_index):
    d = data[2:]
    off = u(d[head_index * 64:(head_index + 1) * 64]) * 2
    n = u(d[off:off + 64])
    raw = bytes.fromhex(d[off + 64:off + 64 + 2 * n])
    return raw.decode("utf-8", errors="replace")


def main():
    latest = int(rpc("eth_blockNumber", [])[0], 16)
    print(f"latest block {latest:,}; scanning {latest - START_BLOCK:,} blocks via {RPC}")

    jobs = {
        "registered": (IDENTITY, T["Registered"]),
        "transfers": (IDENTITY, T["Transfer"]),
        "uri_updates": (IDENTITY, T["URIUpdated"]),
        "feedback": (REPUTATION, T["NewFeedback"]),
        "responses": (REPUTATION, T["ResponseAppended"]),
    }
    raw = {}
    for name, (a, t0) in jobs.items():
        t = time.time()
        raw[name] = logs_for(a, t0, latest)
        print(f"  {name}: {len(raw[name]):,} logs ({time.time() - t:.0f}s)", flush=True)

    rows = [{"agentId": u(l["topics"][1][2:]), "owner": addr(l["topics"][2]),
             "agentURI": dyn_string(l["data"], 0), "block": u(l["blockNumber"][2:]),
             "tx": l["transactionHash"]} for l in raw["registered"]]
    pd.DataFrame(rows).to_csv(DATA / "registered.csv", index=False)

    rows = [{"agentId": u(l["topics"][3][2:]), "from": addr(l["topics"][1]), "to": addr(l["topics"][2]),
             "block": u(l["blockNumber"][2:])} for l in raw["transfers"]]
    pd.DataFrame(rows).to_csv(DATA / "transfers.csv", index=False)

    rows = [{"agentId": u(l["topics"][1][2:]), "updatedBy": addr(l["topics"][2]),
             "newURI": dyn_string(l["data"], 0), "block": u(l["blockNumber"][2:])} for l in raw["uri_updates"]]
    pd.DataFrame(rows).to_csv(DATA / "uri_updates.csv", index=False)

    rows = []
    for l in raw["feedback"]:
        w = words(l["data"])
        rows.append({"agentId": u(l["topics"][1][2:]), "client": addr(l["topics"][2]),
                     "feedbackIndex": u(w[0]), "value": i128(w[1]), "valueDecimals": u(w[2]),
                     "tag1": dyn_string(l["data"], 3), "tag2": dyn_string(l["data"], 4),
                     "endpoint": dyn_string(l["data"], 5), "feedbackURI": dyn_string(l["data"], 6),
                     "block": u(l["blockNumber"][2:]), "tx": l["transactionHash"]})
    pd.DataFrame(rows).to_csv(DATA / "feedback.csv", index=False)

    rows = [{"agentId": u(l["topics"][1][2:]), "client": addr(l["topics"][2]),
             "responder": addr(l["topics"][3]), "block": u(l["blockNumber"][2:])} for l in raw["responses"]]
    pd.DataFrame(rows).to_csv(DATA / "responses.csv", index=False)

    meta = {"rpc": RPC, "start_block": START_BLOCK, "latest_block": latest,
            "extracted_at": pd.Timestamp.utcnow().isoformat(),
            "counts": {k: len(v) for k, v in raw.items()}}
    (DATA / "extract_meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta["counts"]))


if __name__ == "__main__":
    main()
