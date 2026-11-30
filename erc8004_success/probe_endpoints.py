"""Step 3: is the agent reachable today? MCP / A2A handshake on every declared endpoint.

Same checks as the lcas census (Oct 2026):
  MCP  POST initialize -> notifications/initialized -> tools/list (no tools are called)
  A2A  GET the declared agent card; if it is not a card, try /.well-known/agent-card.json
       and /.well-known/agent.json on the same origin
  401 / 403 count as "auth_required", not working.

Each run is written as data/<chain>/probes/probe_<date>.csv. Run it daily (Task Scheduler
or cron) and labels.py turns the snapshots into an uptime share. A single snapshot is a
post-window outcome for cohorts older than the label window; it is never a feature.

At most CAP_PER_HOST endpoints are probed per host; the rest inherit the host's majority
result (probe_imputed = 1), because template platforms serve thousands of identical agents.

  python erc8004_success/probe_endpoints.py --chain base eth
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from collect_files import stable_rank
from common import UA, chain_dir

CAP_PER_HOST = 50
TIMEOUT = 8
MCP_HEADERS = {**UA, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "erc8004-research-probe", "version": "0.2"}}}


def _rpc_body(r: requests.Response):
    """JSON-RPC message from a JSON or SSE response."""
    ct = r.headers.get("content-type", "")
    text = r.text[:200_000]
    if "event-stream" in ct:
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    continue
        return None
    try:
        return r.json()
    except ValueError:
        return None


def probe_mcp(url: str) -> dict:
    t = time.time()
    try:
        r = requests.post(url, json=INIT, headers=MCP_HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return {"status": "timeout"}
    if r.status_code in (401, 403):
        return {"status": "auth_required"}
    if r.status_code != 200:
        return {"status": f"http_{r.status_code}"}
    j = _rpc_body(r)
    if not isinstance(j, dict) or "result" not in j:
        return {"status": "wrong_protocol"}
    out = {"status": "ok", "latency_ms": int((time.time() - t) * 1000)}
    h = dict(MCP_HEADERS)
    if r.headers.get("mcp-session-id"):
        h["Mcp-Session-Id"] = r.headers["mcp-session-id"]
    try:
        requests.post(url, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=h,
                      timeout=TIMEOUT)
        tl = _rpc_body(requests.post(url, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                                     headers=h, timeout=TIMEOUT))
        out["n_tools"] = len(((tl or {}).get("result") or {}).get("tools") or [])
    except requests.RequestException:
        pass
    return out


def _is_card(j) -> bool:
    return isinstance(j, dict) and bool(j.get("name")) and any(
        k in j for k in ("skills", "capabilities", "url", "protocolVersion", "defaultInputModes"))


def probe_a2a(url: str) -> dict:
    parts = urllib.parse.urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    last = "wrong_protocol"
    for u in (url, origin + "/.well-known/agent-card.json", origin + "/.well-known/agent.json"):
        t = time.time()
        try:
            r = requests.get(u, headers=UA, timeout=TIMEOUT)
        except requests.RequestException:
            last = "timeout"
            continue
        if r.status_code in (401, 403):
            return {"status": "auth_required"}
        if r.status_code != 200:
            last = f"http_{r.status_code}"
            continue
        try:
            j = r.json()
        except ValueError:
            continue
        if _is_card(j):
            return {"status": "ok", "latency_ms": int((time.time() - t) * 1000),
                    "n_tools": len(j.get("skills") or [])}
        if "eip-8004#registration" in str(j.get("type", "")):
            last = "registration_file_not_card"
    return {"status": last}


def probe(kind_url: tuple[str, str]) -> dict:
    kind, url = kind_url
    if not url.lower().startswith(("http://", "https://")):
        return {"status": "not_http"}
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in ("localhost", "127.0.0.1") or host.endswith(".local"):
        return {"status": "local"}
    return probe_mcp(url) if kind == "mcp" else probe_a2a(url)


def endpoints(ag: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in ag.itertuples():
        for item in str(r.endpoints or "").split("|"):
            name, _, url = item.partition("=")
            if name in ("mcp", "a2a") and url.strip():
                rows.append({"agentId": r.agentId, "kind": name, "url": url.strip()})
    return pd.DataFrame(rows, columns=["agentId", "kind", "url"])


def run_chain(chain: str, workers: int) -> None:
    d = chain_dir(chain)
    ag = pd.read_csv(d / "agents.csv", low_memory=False)
    ep = endpoints(ag[ag["file_imputed"] == 0])
    if ep.empty:
        print(f"{chain}: no MCP/A2A endpoints declared")
        return
    ep["host"] = ep["url"].map(lambda u: urllib.parse.urlsplit(u).netloc.lower())
    uniq = ep.drop_duplicates(["kind", "url"]).copy()
    uniq["rank"] = uniq["url"].map(stable_rank)
    todo = uniq.sort_values("rank").groupby("host").head(CAP_PER_HOST)
    print(f"{chain}: {len(ep):,} declared endpoints, {len(uniq):,} distinct, probing {len(todo):,}", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(probe, zip(todo["kind"], todo["url"])))
    todo = pd.concat([todo.reset_index(drop=True), pd.DataFrame(res)], axis=1)
    print(f"  probed in {time.time() - t0:.0f}s")

    out = uniq.merge(todo[["kind", "url", "status", "latency_ms", "n_tools"]], on=["kind", "url"], how="left")
    out["probe_imputed"] = out["status"].isna().astype(int)
    host_mode = todo.groupby("host")["status"].agg(lambda s: s.mode().iat[0])
    out.loc[out["status"].isna(), "status"] = out.loc[out["status"].isna(), "host"].map(host_mode)
    out["ok"] = out["status"].eq("ok").astype(int)
    out["checked_at"] = pd.Timestamp.now("UTC").isoformat()
    pdir = d / "probes"
    pdir.mkdir(exist_ok=True)
    out.drop(columns=["rank", "agentId"]).to_csv(pdir / f"probe_{pd.Timestamp.now('UTC').date()}.csv", index=False)
    print(out.groupby("kind")["status"].value_counts().unstack(0).fillna(0).astype(int).to_string())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", nargs="+", default=["base", "eth"])
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()
    for c in args.chain:
        run_chain(c, args.workers)


if __name__ == "__main__":
    main()
