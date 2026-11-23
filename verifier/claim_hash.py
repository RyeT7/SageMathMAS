from __future__ import annotations

import copy
import hashlib
import json


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_claim_hash(claim: dict) -> str:
    body = {k: v for k, v in claim.items() if k != "claim_hash"}
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def seal(claim: dict) -> dict:
    sealed = copy.deepcopy(claim)
    sealed["claim_hash"] = compute_claim_hash(sealed)
    return sealed


def hash_matches(claim: dict) -> bool:
    return isinstance(claim.get("claim_hash"), str) and claim["claim_hash"] == compute_claim_hash(claim)
