# ERC-8004 pilot

Does our DApp success-modelling approach carry over to ERC-8004 agents? This folder runs the recipe end to end on Ethereum mainnet. The findings and the plan are in the team doc "ERC-8004 agents: feasibility of a data and success-modelling pipeline".

| Script | Does | Time |
|---|---|---|
| `extract_events.py` | Every Identity and Reputation registry event since deployment (block 24,339,871, 29 Jan 2026), via a public RPC that allows wide `eth_getLogs` ranges | ~30 min |
| `pilot_analysis.py` | Owner concentration, URI schemes, bulk-rater (Sybil) screening, two success labels, and an early-prediction model on expanding registration-month folds | ~1 min |
| `resolve_sample.py` | Resolves a stratified sample of registration files (HTTPS, `data:`, IPFS) and checks them against the registration-v1 schema | ~1 min |

```powershell
.\.venv\Scripts\python erc8004_pilot\extract_events.py
.\.venv\Scripts\python erc8004_pilot\pilot_analysis.py
.\.venv\Scripts\python erc8004_pilot\resolve_sample.py --n 400
```

`data/` holds the raw events (not in Git; rebuild with `extract_events.py`). `results/` holds `summary.json`, `monthly.csv`, `top_clients.csv`, `pilot_dataset.csv`, `pilot_model_eval.csv` and the registration-file sample.

Headline numbers (data through 29 Nov 2026):

- 56,813 agents and 11,045 owners; the top 10 owners hold 58%.
- 38,185 feedback records; one automated rater wrote 90.4% of them, and 6 bulk raters wrote 96.1%.
- Organic feedback in days 90–180: 12 positives among 34,110 eligible agents. That's too few to model.
- About 22% of resolvable registration files are valid v1 files with a service. 0 of 20 IPFS links resolved on public gateways.

Ethereum holds about 5% of registrations. Base holds most of them, and almost all the genuine agents. Our AWS dataset covers Ethereum only, so the next step is Base data.
