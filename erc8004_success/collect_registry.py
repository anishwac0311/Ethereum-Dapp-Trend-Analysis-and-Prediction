"""Step 1: every Identity / Reputation / Validation registry event, per chain.

One eth_getLogs filter covers all three registries and every event topic, so each block
range is read once. Identity events (Registered, Transfer, URIUpdated, MetadataSet) are
kept up to REG_CUTOFF + WINDOW, so every sampled agent has its full feature window.
Reputation and Validation events are read through the chain head, because they carry the
outcome.

Resumable: the range is cut into fixed segments; finished segments are recorded in
data/<chain>/_state.json and their rows appended to data/<chain>/<event>.csv. A rerun skips
finished segments and extends the last one to the new head.

  python erc8004_success/collect_registry.py --chain base eth
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from common import chain_dir, decode, rpc, rpc_logs
from config import CHAINS, EVENTS, IDENTITY, REG_CUTOFF, REPUTATION, TOPICS, VALIDATION, WINDOW

SEGMENT_CHUNKS = 50
BY_TOPIC = {TOPICS[ev]: name for name, (_, ev, _) in EVENTS.items()}


def block_at(url: str, when: pd.Timestamp, lo: int, hi: int) -> int:
    """Last block with timestamp <= when (binary search)."""
    target = int(when.timestamp())
    while lo < hi:
        mid = (lo + hi + 1) // 2
        b, _ = rpc(url, "eth_getBlockByNumber", [hex(mid), False])
        if int(b["timestamp"], 16) <= target:
            lo = mid
        else:
            hi = mid - 1
    return lo


def fetch_segment(cfg: dict, lo: int, hi: int, id_hi: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    topics = [[v for k, v in TOPICS.items() if k != "AuthorizationUsed"]]
    for a in range(lo, hi + 1, cfg["step"]):
        b = min(a + cfg["step"] - 1, hi)
        addrs = [IDENTITY, REPUTATION, VALIDATION] if a <= id_hi else [REPUTATION, VALIDATION]
        for l in rpc_logs(cfg["rpc"], {"address": addrs, "topics": topics}, a, b):
            name = BY_TOPIC.get(l["topics"][0])
            if name is None or l["address"].lower() != EVENTS[name][0]:
                continue
            row = decode(EVENTS[name][1], l)
            if EVENTS[name][2] == "identity" and row["block"] > id_hi:
                continue
            out.setdefault(name, []).append(row)
    return out


def run_chain(chain: str, workers: int) -> None:
    cfg = CHAINS[chain]
    d = chain_dir(chain)
    state_p = d / "_state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    head = int(rpc(cfg["rpc"], "eth_blockNumber", [])[0], 16)
    if "identity_hi" not in state:
        when = pd.Timestamp(REG_CUTOFF) + pd.Timedelta(days=WINDOW + 1)
        state["identity_hi"] = block_at(cfg["rpc"], when, cfg["deploy_block"], head)
    id_hi = state["identity_hi"]
    done = {int(k): v for k, v in state.get("segments", {}).items()}

    seg = cfg["step"] * SEGMENT_CHUNKS
    jobs = []
    for s in range(cfg["deploy_block"], head + 1, seg):
        e = min(s + seg - 1, head)
        if s in done and done[s] >= e:
            continue
        jobs.append((done.get(s, s - 1) + 1, e, s))
    print(f"{chain}: head {head:,}, identity events to {id_hi:,}, {len(jobs)} segments to read", flush=True)

    t0, n_rows = time.time(), 0
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fetch_segment, cfg, lo, hi, id_hi): (lo, hi, s) for lo, hi, s in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            lo, hi, s = futs[f]
            for name, rows in f.result().items():
                p = d / f"{name}.csv"
                pd.DataFrame(rows).to_csv(p, mode="a", header=not p.exists(), index=False)
                n_rows += len(rows)
            done[s] = hi
            state["segments"] = {str(k): v for k, v in sorted(done.items())}
            state_p.write_text(json.dumps(state))
            if i % 20 == 0 or i == len(jobs):
                print(f"  {chain}: {i}/{len(jobs)} segments, {n_rows:,} rows, {time.time() - t0:.0f}s", flush=True)

    for name in EVENTS:
        p = d / f"{name}.csv"
        if p.exists():
            df = pd.read_csv(p, low_memory=False)
            df = df.drop_duplicates(["tx", "log_index"]).sort_values(["block", "log_index"])
            df.to_csv(p, index=False)
            print(f"  {chain}/{name}: {len(df):,}")
    meta = {"chain": chain, "head": head, "identity_hi": id_hi, "reg_cutoff": REG_CUTOFF,
            "extracted_at": pd.Timestamp.now("UTC").isoformat()}
    (d / "extract_meta.json").write_text(json.dumps(meta, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", nargs="+", default=["base", "eth"], choices=list(CHAINS))
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    for c in args.chain:
        run_chain(c, args.workers)


if __name__ == "__main__":
    main()
