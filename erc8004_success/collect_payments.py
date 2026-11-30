"""Step 4: paid usage. USDC received by agent wallets, and whether it settled as x402.

x402 settles on-chain as an EIP-3009 authorized USDC transfer: the USDC contract emits
AuthorizationUsed(authorizer, nonce) next to the Transfer, and a facilitator submits the
transaction for the payer (Xiong et al. 2026, appendix on x402). We therefore
  1. scan USDC Transfer logs whose recipient is an agent wallet (topic filter, up to
     2,500 wallets per call; each batch is read from its first registration to its last
     registration + the label window), and
  2. verify, from the transaction receipt, that the first transfer from each distinct
     payer carried a matching AuthorizationUsed (x402 = 1). Payers past MAX_VERIFY per
     wallet are left unverified (x402 = NaN).

Wallets: CAIP-10 wallets declared in the registration file (agentWallet service entries,
often the x402 payTo) and the on-chain agentWallet (MetadataSet before the identity cutoff);
the owner only when neither exists. Many operators use one wallet for many agents;
build_dataset.py credits a wallet's payers to every agent on that wallet.

Population: agents whose window-end registration file declares a service or x402 support,
since only those can take payments. Widen it with --all.

  python erc8004_success/collect_payments.py --chain base
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

from collect_registry import block_at
from common import chain_dir, rpc, rpc_logs
from config import CHAINS, LABEL, TOPICS

BATCH = 2500  # largest topic list the Tenderly gateway accepts (5,000 is refused)
SEGMENT_CHUNKS = 50
MAX_VERIFY = 40


def wallets(chain: str, all_agents: bool) -> pd.DataFrame:
    d = chain_dir(chain)
    ag = pd.read_csv(d / "agents.csv", low_memory=False)
    if not all_agents:
        ag = ag[(ag["deployed"] == 1) | (ag["x402"] == 1)]
    base = ag[["agentId", "owner", "reg_block", "reg_ts"]]
    rows = [base.assign(wallet=ag["file_wallets"].fillna("").str.split("|")).explode("wallet")]
    p = d / "metadata.csv"
    if p.exists():
        md = pd.read_csv(p, low_memory=False)
        aw = md[md["key"] == "agentWallet"].sort_values("block").groupby("agentId")["value"].last()
        aw = aw[aw.str.match(r"^0x[0-9a-fA-F]{40}$", na=False) & (aw != "0x" + "0" * 40)]
        rows.append(base.assign(wallet=base["agentId"].map(aw)))
    w = pd.concat(rows)
    w["wallet"] = w["wallet"].str.lower()
    w = w[w["wallet"].str.match(r"^0x[0-9a-f]{40}$", na=False)]
    fallback = base[~base["agentId"].isin(w["agentId"])].assign(wallet=lambda x: x["owner"].str.lower())
    w = pd.concat([w, fallback]).drop_duplicates(["agentId", "wallet"])
    w["wallet_source"] = np.where(w["wallet"] == w["owner"].str.lower(), "owner", "agent_wallet")
    return w


def scan(cfg: dict, addrs: list[str], lo: int, hi: int) -> list[dict]:
    topics = [TOPICS["Transfer"], None, ["0x" + "0" * 24 + a[2:] for a in addrs]]
    rows = []
    for a in range(lo, hi + 1, cfg["step"]):
        for l in rpc_logs(cfg["rpc"], {"address": cfg["usdc"], "topics": topics}, a, min(a + cfg["step"] - 1, hi)):
            rows.append({"block": int(l["blockNumber"], 16), "ts": int(l["blockTimestamp"], 16),
                         "tx": l["transactionHash"], "log_index": int(l["logIndex"], 16),
                         "payer": "0x" + l["topics"][1][-40:], "wallet": "0x" + l["topics"][2][-40:],
                         "usd": int(l["data"], 16) / 1e6})
    return rows


def verify(cfg: dict, tx: str, payer: str) -> float:
    rec, err = rpc(cfg["rpc"], "eth_getTransactionReceipt", [tx])
    if err or not rec:
        return np.nan
    for l in rec["logs"]:
        if (l["address"].lower() == cfg["usdc"] and l["topics"][0] == TOPICS["AuthorizationUsed"]
                and l["topics"][1][-40:] == payer[-40:]):
            return 1.0
    return 0.0


def run_chain(chain: str, all_agents: bool, workers: int) -> None:
    cfg = CHAINS[chain]
    d = chain_dir(chain)
    w = wallets(chain, all_agents)
    head = int(rpc(cfg["rpc"], "eth_blockNumber", [])[0], 16)
    # wallets in registration order, so each batch is read only from its first
    # registration to its last registration + the label window
    first = w.groupby("wallet").agg(reg_block=("reg_block", "min"), reg_ts=("reg_ts", "max")).sort_values("reg_block")
    addrs = first.index.tolist()
    batches = []
    for b in range(0, len(addrs), BATCH):
        g = first.iloc[b:b + BATCH]
        end_ts = pd.Timestamp(int(g["reg_ts"].max()) + LABEL[1] * 86400, unit="s")
        hi = head if end_ts >= pd.Timestamp.now() else block_at(cfg["rpc"], end_ts, int(g["reg_block"].min()), head)
        batches.append((b, int(g["reg_block"].min()), hi))
    print(f"{chain}: {len(w):,} agents, {len(addrs):,} wallets, batches {batches}", flush=True)
    w.to_csv(d / "payment_wallets.csv", index=False)

    state_p = d / "_payments_state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    key = hashlib.md5("|".join(addrs).encode()).hexdigest()
    if state.get("wallets_hash") != key:
        state = {"wallets_hash": key, "done": []}
    done = set(map(tuple, state["done"]))
    out_p = d / "payments_raw.csv"
    if not done and out_p.exists():
        out_p.unlink()

    seg = cfg["step"] * SEGMENT_CHUNKS
    jobs = [(b, s, min(s + seg - 1, hi)) for b, lo, hi in batches
            for s in range(lo, hi + 1, seg) if (b, s) not in done]
    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(scan, cfg, addrs[b:b + BATCH], s, e): (b, s) for b, s, e in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            rows = f.result()
            if rows:
                pd.DataFrame(rows).to_csv(out_p, mode="a", header=not out_p.exists(), index=False)
            done.add(futs[f])
            state["done"] = sorted(done)
            state_p.write_text(json.dumps(state))
            if i % 50 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} segments, {time.time() - t0:.0f}s", flush=True)

    pay = pd.read_csv(out_p) if out_p.exists() else pd.DataFrame(
        columns=["block", "ts", "tx", "log_index", "payer", "wallet", "usd"])
    pay = pay.drop_duplicates(["tx", "log_index"])
    pay = pay[pay["payer"] != pay["wallet"]]
    first = pay.sort_values("block").drop_duplicates(["wallet", "payer"])
    first = first.groupby("wallet").head(MAX_VERIFY)
    print(f"  {len(pay):,} inbound USDC transfers; verifying {len(first):,} payer-wallet pairs", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        first["x402"] = list(ex.map(lambda r: verify(cfg, r[0], r[1]), zip(first["tx"], first["payer"])))
    pay = pay.merge(first[["wallet", "payer", "x402"]], on=["wallet", "payer"], how="left")
    pay.to_csv(d / "payments.csv", index=False)
    v = pay.drop_duplicates(["wallet", "payer"])["x402"]
    print(f"  payer-wallet pairs: {len(v):,}; x402-verified {int((v == 1).sum()):,}, "
          f"plain transfers {int((v == 0).sum()):,}, unverified {int(v.isna().sum()):,}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", nargs="+", default=["base"])
    ap.add_argument("--all", action="store_true", help="scan every sampled agent, not only deployed ones")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    for c in args.chain:
        run_chain(c, args.all, args.workers)


if __name__ == "__main__":
    main()
