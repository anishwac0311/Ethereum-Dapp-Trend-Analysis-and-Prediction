"""Chains, contracts, windows and thresholds for the ERC-8004 success pipeline.

Everything tunable lives here so the sample can be widened later (more chains, later
registration cutoffs, other horizons) without touching the scripts.
"""
from __future__ import annotations

from pathlib import Path

PKG = Path(__file__).resolve().parent
DATA = PKG / "data"
OUT = PKG / "results"

IDENTITY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432"
REPUTATION = "0x8004baa17c55a88189ae136b182e5fda19de9b63"
VALIDATION = "0x8004cc8439f36fd5f9f049d9ff86523df6daab58"

# The registries sit at the same CREATE2 address on every chain; only the deploy block,
# the log source and the payment token differ.
# `rpc` must serve archive eth_getLogs; `step` is the widest block range it accepts per
# call (ranges that still fail are split in half). Both public RPCs below return
# blockTimestamp on every log, so no block-time lookups are needed.
CHAINS = {
    "base": {
        "chain_id": 8453,
        "rpc": "https://base.gateway.tenderly.co",
        "step": 1_000,
        "blockscout": "https://base.blockscout.com/api",
        "deploy_block": 41_663_783,  # 2026-02-03
        "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
    },
    "eth": {
        "chain_id": 1,
        "rpc": "https://rpc.mevblocker.io",
        "step": 100_000,
        "blockscout": "https://eth.blockscout.com/api",
        "deploy_block": 24_339_871,  # 2026-01-29
        "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    },
}

TOPICS = {
    "Registered": "0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a",
    "URIUpdated": "0x3a2c7fffc2cba7582c690e3b82c453ea02a308326a98a3ad7576c606336409fb",
    "MetadataSet": "0x2c149ed548c6d2993cd73efe187df6eccabe4538091b33adbd25fafdb8a1468b",
    "Transfer": "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef",
    "NewFeedback": "0x6a4a61743519c9d648a14e6493f47dbe3ff1aa29e7785c96c8326a205e58febc",
    "FeedbackRevoked": "0x25156fd3288212246d8b008d5921fde376c71ed14ac2e072a506eb06fde6d09d",
    "ResponseAppended": "0xb1c6be0b5b8aef6539e2fac0fd131a2faa7b49edf8e505b5eb0ad487d56051d4",
    "ValidationRequest": "0x530436c3634a98e1e626b0898be2f1e9980cc1bd2a78c07a0aba52d0a48a5059",
    "ValidationResponse": "0xafddf629e874ccc3963b6a888c477bd464a6c8525024fc88759ea3b2326349ae",
    "AuthorizationUsed": "0x98de503528ee59b575ef0c0a2576a82497bfc029a5685b209e9ec333479b10a5",
}

# Which events are pulled from which registry. "identity" events are only needed up to the
# registration cutoff + feature window; reputation events are needed through today
# because they carry the post-window outcome.
EVENTS = {
    "registered": (IDENTITY, "Registered", "identity"),
    "transfers": (IDENTITY, "Transfer", "identity"),
    "uri_updates": (IDENTITY, "URIUpdated", "identity"),
    "metadata": (IDENTITY, "MetadataSet", "identity"),
    "feedback": (REPUTATION, "NewFeedback", "outcome"),
    "revoked": (REPUTATION, "FeedbackRevoked", "outcome"),
    "responses": (REPUTATION, "ResponseAppended", "outcome"),
    "val_requests": (VALIDATION, "ValidationRequest", "outcome"),
    "val_responses": (VALIDATION, "ValidationResponse", "outcome"),
}

# ---------------- sample definition ----------------
# Registrations up to this date form the study population. Base's October 2026 mass-mint
# (~1M template agents in 12 days) comes after it, and none of those cohorts can be
# labelled yet anyway.
REG_CUTOFF = "2026-07-31"

# ---------------- modelling windows (days since registration) ----------------
WINDOW = 30                # features use days [0, WINDOW)
LABEL = (90, 180)          # outcome window; mirrors DApp months 10-12 after a k-month window
PERIOD = 30                # activity is bucketed into 30-day periods for the relative rule

# ---------------- Sybil screening ----------------
BULK_AGENTS = 50           # a client that rated >= this many agents is a bulk rater
LOCKSTEP_MIN_SHARED = 5    # agents sharing >= this many clients ...
LOCKSTEP_JACCARD = 0.5     # ... with client-set Jaccard >= this are linked
LOCKSTEP_MIN_AGENTS = 3    # a client rating >= this many agents of one linked component is flagged
COHORT_WINDOW_MIN = 30     # clients whose first feedback falls in one such bucket form a debut cohort
COHORT_MIN_CLIENTS = 3     # an agent rated by >= this many members of one debut cohort is farmed ...
COHORT_MIN_AGENTS = 3      # ... and the cohort is a farm when it farms >= this many agents
TEMPLATE_MIN_RECORDS = 10  # automated-writer check applies to clients with at least this many records
TEMPLATE_MAX_EFF = 1.5     # effective number of (value, tag1, tag2) templates at or below this
BURST_HOURS = 24           # one-shot clients landing on one agent within this many hours ...
BURST_MIN_CLIENTS = 10     # ... in groups at least this large are a burst

# ---------------- success definition ----------------
# Primary label: >= REF_CP distinct genuine counterparties in the label window, and the
# label-window activity is >= REF_REL of the early-window activity (does not fade).
REF_CP, REF_REL = 3, 0.25
MODEL_TARGET = "y_retained"  # >= 1 counterparty in the label window; y_sustained has 54 positives in the first build
GRID_CP = (1, 2, 3, 5, 10)
GRID_REL = (0.0, 0.25, 0.5)
SOFT_CENTER, SOFT_SCALE = 3, 0.6    # logistic ramp on log counterparties around 3
TIERS = ((0, "dead"), (1, "alive"), (2, "used"), (3, "sustained"), (4, "breakout"))
BREAKOUT_CP = 10
BREAKOUT_USD = 100.0

# ---------------- deduplication ----------------
DUP_JACCARD = 0.8          # word-trigram Jaccard on name + description
