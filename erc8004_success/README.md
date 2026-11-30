# ERC-8004 agent success: data pipeline, success definition, first model

A separate work piece (branch `erc8004-success`, folder `erc8004_success/`). The ERC-8004
pilot in `erc8004/` is left as is. This folder re-collects everything from chain, defines
what a *successful* ERC-8004 agent is by re-using the DApp success modelling (`model/`),
and adapts it to what the 2026 measurement work says actually separates working agents
from the rest. It is meant as a sample to improve on, not a finished model.

## 1. What makes an ERC-8004 agent successful (research)

ERC-8004 gives an agent an on-chain identity (Identity Registry, an ERC-721 whose token URI
points at a registration file listing services: MCP, A2A, web, OASF, ENS, x402 support),
a Reputation Registry where any non-owner wallet can post feedback, and a Validation
Registry. Registration and feedback are free and permissionless, which drives everything
below.

- **Registrations are not agents.** The October 2026 census by lcas found 1,197,364
  registrations on Ethereum and Base, but only 830 distinct agents whose MCP/A2A endpoint
  answers (~0.1%) behind ~430 operators, 164 active in the last 90 days. The collapse is
  mainly deduplication: one platform minted ~1.04M near-identical cards. Dedup used shared
  endpoint host+path and name/description word-trigram Jaccard >= 0.8
  ([lcas, State of ERC-8004](https://lcas.cloud/report)). BAS finds 977 of 941,487
  registrations serve their own agent card
  ([BAS](https://www.bas.io/blog/how-bas-checks-8004-agents)).
- **Raw feedback is mostly Sybil.** Tracing each reviewer's first native-token funder flags
  90.6% of Base reviewers (73.5% Ethereum) as coordinated. Removing that feedback leaves 89.4%
  of rated Base agents with no reputation at all. The paper also describes repeated
  targeting (one reviewer rating one agent again and again) and queue sweeps (reviewers
  moving across many agents with the same score modes and tag templates)
  ([Can Trustless Agents Be Trusted?, arXiv 2606.26028](https://arxiv.org/abs/2606.26028)).
- **Paid usage is the hard-to-fake signal, and it is rare.** Only 52 agents have reviews that
  cite a paid job ([Onchain Agent Intel](https://onchainagentintel.io/commerce-backed-agents)).
  "Paid" is easy to overcount: owner wallets are shared across thousands of agents. Only 18
  agents showed money arriving at their own declared address in October 2026
  (["Paid" means three different things](https://onchainagentintel.io/blog/paid-means-three-different-things)).
  x402 payments settle on chain as USDC `transferWithAuthorization` (EIP-3009) and emit
  `AuthorizationUsed` plus `Transfer`
  ([OAI docs](https://onchainagentintel.io/docs)).
- **Existing scores mix readiness with usage.** 8004scan v5 weights engagement (feedback) 30%,
  service health 25%, publisher 20%, compliance 15%, momentum 10%, then bands the score by
  evidence tier from other wallets' feedback
  ([8004scan update](https://8004scan.io/updates/leaderboard-scoring-update-2026-03),
  [breakdown](https://brainonbnb.com/board/64)).
- **Spec constraints used here** ([ERC-8004 spec](https://github.com/erc-8004/erc-8004-contracts/blob/master/ERC8004SPEC.md)):
  owners and approved operators cannot rate their own agent, but a fresh wallet can.
  Agent clients SHOULD rate from their `agentWallet`.

What this implies for "success": count **distinct genuine counterparties** of a
**deduplicated** agent: Sybil-screened feedback clients plus verified x402 payers. Never
use raw feedback counts, averages or registration counts. Treat "an endpoint answers" as
a precondition and a tier, not as success.

## 2. Success definition (mirrors `model/labels.py`)

| DApp model (`model/`) | ERC-8004 version (`erc8004_success/`) |
| --- | --- |
| unit: protocol / parent protocol | unit: representative of a duplicate cluster; folds grouped by operator |
| usage: active wallets after heavy-wallet filter | usage: distinct genuine counterparties (`sybil.py` + x402 payers) |
| window: first 3 months | window: days [0, 30) after registration |
| outcome: months 10-12 | outcome: days [90, 180) |
| sustained: >= 1k users and >= 25% of early peak | `y_sustained`: >= 3 counterparties and >= 25% of the scaled early rate |
| soft label, tiers, (T, rho) grid | same functions (`labels.py`), agent-scale constants |

Labels (eligible = registered at least 180 days before the data end):

- `y_sustained`: the reference definition of success.
- `y_retained`: >= 1 counterparty in days 90-180 with the same relative rule. This is the
  modelling target while `y_sustained` has too few positives (`config.MODEL_TARGET`).
- `y_sustained_alive`: `y_sustained` and an endpoint answers in the latest probe.
- `y_tier`: 0 dead, 1 alive (answers, no genuine use), 2 used, 3 sustained, 4 breakout
  (>= 10 counterparties or >= $100 paid in the label window).
- The evaluation grid is T in {1, 2, 3, 5, 10} and rho in {0, 0.25, 0.5}.

Endpoint probes and 8004scan scores are outcomes or external references only. They are
never features, because they exist only from today and would leak.

### Genuine counterparty (`sybil.py`)

A feedback row counts only if none of these flags fire:

| flag | rule | what it catches here |
| --- | --- | --- |
| revoked | FeedbackRevoked for the same (agent, client, index) | |
| bulk | client rated >= 50 agents | liveness monitors, scorecard bots |
| template | >= 10 records with <= 1.5 effective (value, tag) templates | queue sweeps and single-target farms: ~390k identical "miner-vouch" records to one coordinator agent |
| own_operator | client owns an agent of the rated agent's operator | self-review via a sibling wallet |
| ring | client owns an agent, and both operators sit in one mutual-rating community | ~20 agents registered within 30 minutes on `*-api.vercel.app` rating each other |
| lockstep | client rates >= 3 agents of a component of agents with near-identical client sets (>= 5 shared, Jaccard >= 0.5) | the same ring when raters are fresh wallets |
| cohort | wallets debuting in the same 30-minute bucket that each spread over >= 3 shared agents, each farmed by >= 3 of them | ~24 wallets that debuted within 15 minutes and rated a 125-agent name-generator fleet |
| burst | one-shot clients landing on one agent in groups of >= 10 within 24 h | fresh-wallet farms |

Only ~21% of feedback rows survive. x402 payments count only when the receipt holds an
`AuthorizationUsed` by the payer, the payment follows registration, the payer is not the
agent's own operator, and the payer did not pay >= 50 wallets.

## 3. Pipeline

| step | script | output (under `data/<chain>/` unless noted) |
| --- | --- | --- |
| registry events | `collect_registry.py` | `registered.csv`, `uri_updates.csv`, `metadata.csv`, `transfers.csv`, `feedback.csv`, `revoked.csv`, `responses.csv`, `val_requests.csv`, `val_responses.csv` |
| registration files | `collect_files.py` | `agents.csv` (file as of day 30, services, wallets, `deployed`) |
| endpoint probes | `probe_endpoints.py` | `probes/probe_<date>.csv` (MCP initialize + tools/list, A2A card) |
| x402 payments | `collect_payments.py` | `payments_raw.csv`, `payments.csv`, `payment_wallets.csv` |
| dedup + Sybil + labels + features | `build_dataset.py` (`dedup.py`, `sybil.py`, `labels.py`) | `results/agents_all.csv`, `dataset.csv`, `funnel.csv`, `top_clients.csv`, `summary.json` |
| model | `model.py` | `results/model_eval.csv`, `model_bootstrap.csv`, `drivers.csv`, `permutation_importance.csv`, `predictions_young.csv` |
| external check | `external_8004scan.py` | `results/external_8004scan.{csv,json}` |
| dashboard | `../demo/script/build_agents.py` | `demo/site/data_agents.js` (the Agents page) and `dashboard/backend/agent_data/agents.json` (`/api/agents/*`) |

```
python erc8004_success/run_all.py                # everything (first run: hours, mostly payments)
python erc8004_success/run_all.py --from build   # labels, features, model only
python erc8004_success/run_all.py --daily        # new events, file and probe snapshots, rebuild
```

Every collector resumes from its state file (`data/<chain>/_state.json`,
`_payments_state.json`, `files/cache.pkl`), so the daily run only fetches what is new.
Probes accumulate one snapshot per day. That is what will eventually turn `alive_now`
into a real uptime history.

Sample: agents registered from deployment (Base 2026-02-03, Ethereum 2026-01-29) to
`REG_CUTOFF` = 2026-07-31. Outcome events (feedback, payments) are collected to the head.
That leaves out the October mass-mint on Base by design, and keeps the sample at about 107k
registrations.

### Data-source notes

- **Logs:** Tenderly's public Base gateway (1,000-block cap, ~0.3 s per call, returns
  `blockTimestamp`, topic arrays up to 2,500 entries) and mevblocker for Ethereum. Blockscout
  rate-limits to ~10 requests per 2 minutes, which is unusable at this scale. Other public Base
  RPCs cap ranges at 10-100 blocks.
- **IPFS:** only `ipfs.filebase.io` and `gw.ipfs-lens.dev` served files reliably. ipfs.io,
  dweb.link, w3s.link and nftstorage.link returned 403, and Pinata returned 429.
- **8004scan:** public API `https://www.8004scan.io/api/v1/public/agents/{chainId}/{tokenId}`.

## 4. First results (data end 2026-11-30)

Funnel, all chains (agents / duplicate-cluster representatives / operators):

| stage | agents | reps | operators |
| --- | --- | --- | --- |
| registered | 107,265 | 55,107 | 20,642 |
| has URI | 69,593 | 49,539 | 15,402 |
| valid JSON file | 34,419 | 22,274 | 10,305 |
| declares a service | 12,244 | 8,114 | 2,524 |
| MCP/A2A answers today | 1,292 | 728 | 141 |
| any genuine counterparty | 1,794 | 1,398 | 824 |

Payments: 222,395 inbound USDC transfers to 4,929 agent wallets on Base, of which 1,379
payer-wallet pairs are verified x402 settlements.

**Labels.** Among 38,777 eligible representatives (cohorts 2026-01 to 2026-06):

- 54 are sustained successes (0.14%), and 13 of those are breakouts.
- 173 are retained (0.45%).
- Only 5 are sustained and answer an endpoint today.
- Tiers: 38,007 dead, 574 alive only, 142 used, 41 sustained, 13 breakout.
- Before payments were added, feedback alone gave only 6 sustained agents.

Nearly every success is an x402-paid Base agent, for example ChainInsight AI, Koa
Confidential Coprocessor, Convrgent, DataAnalyst Pro, Graph Advocate and Delx. The main
exception is Pheasant Network on Ethereum, which is feedback-only. That matches the research:
payment is the signal that survives Sybil screening.

**Traits of successful agents** (`drivers.csv`, success rate with the trait vs the base rate):

| trait | lift |
| --- | --- |
| early paying users | 19x |
| any early counterparty | 13x |
| declares OASF | 6x |
| IPFS-hosted file | 5.5x |
| MCP | 4.7x |
| A2A | 4.2x |
| updates its URI early | 3.8x |
| deployed (declares a service) | 3.1x |

The strongest permutation importances are owner fleet size (negative: big fleets are
spam), early counterparties and payers, chain, and operator size.

**Prediction from the first 30 days** (`y_retained`, pooled out-of-fold over cohorts
2026-02 to 2026-06, 31,447 agents, 169 positives, base rate 0.54%):

| model | ROC-AUC | PR-AUC | precision at k |
| --- | --- | --- | --- |
| persistence (early counterparties) | 0.634 | 0.036 | 0.083 |
| Szabo-Huberman (log early counterparties) | 0.628 | 0.027 | 0.041 |
| readiness only (registration file) | 0.673 | 0.021 | 0.030 |
| L2 logistic, all features | 0.665 | 0.042 | 0.083 |
| HGB | 0.693 | 0.038 | 0.053 |
| soft-label HGB | 0.678 | 0.046 | 0.083 |

The models reach 5-8x the base rate in PR-AUC, but none beats the Szabo-Huberman baseline
significantly. In the operator-clustered bootstrap, soft-label HGB gains +0.016 PR-AUC with
a 95% CI of [-0.038, 0.063]. The earliest fold trains on 4 positives. As in the DApp work,
early usage carries most of the signal. The registration file adds ranking power (ROC) but
little precision.

**External check.** The current 8004scan score for a case-control sample of 589 agents
reaches AUC 0.70 for `y_retained` and 0.87 for `y_sustained_alive`, with Spearman 0.40 against
label-window counterparties. That is comparable to our day-30 models, but 8004scan sees
today's data, so it is not an out-of-time competitor. Agents in its top decile are retained
5.5x as often as the rest.

## 5. Caveats and next steps

- **First-funder clustering** (the paper's main Sybil signal) is not done yet. It needs each
  reviewer's first incoming native transfer, one trace per reviewer. This is the first thing
  to add. The ring, lockstep and cohort rules are a cheap stand-in.
- **HTTPS registration files are mutable.** The "as of day 30" file is exact only for
  `data:` and IPFS URIs (`asof_exact`). HTTPS files are today's version, and
  `file_imputed` marks files copied from host siblings.
- **One probe snapshot.** `alive_now` is today only. Run `--daily` to build history.
- **Payments** are scanned on Base only, for agents that are deployed or advertise x402.
  Wallets come from the registration file (CAIP-10) or on-chain `agentWallet`, falling back
  to the owner. Owner wallets shared across agents can over-attribute.
- **Payers are not Sybil-screened** beyond the receipt check, own-operator exclusion and the
  >= 50-wallet crawler rule. Many payments are micro amounts (cents). First-funder
  clustering of payers belongs in the same step as for reviewers.
- **Rare positives.** 54 sustained successes is still thin, so `y_retained` is the modelling
  target (`config.MODEL_TARGET`). Each month adds a cohort. A shorter horizon
  (`LABEL = (60, 120)`) is a config change.
- Sybil thresholds are in `config.py`. Each rule's docstring names the case it was written
  for, so a stricter or looser screen can be compared by rebuilding.
