from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .kinds import get_kind
from .model import Evidence, Verdict

DEFAULT_CALIBRATION = os.path.join(os.path.dirname(__file__), "calibration.json")


@dataclass
class VerifierConfig:
    verify_threshold: float = 0.99
    reject_threshold: float = 0.01
    prior: float = 0.5
    notebook_timeout: float = 60.0
    check_timeout: float = 20.0
    numeric_points: int = 20
    interval_points: int = 8
    root_starts: int = 60
    backends: tuple[str, ...] = ("maxima", "sympy", "giac", "fricas")
    calibration_path: str = DEFAULT_CALIBRATION
    calibration: dict | None = field(default=None, repr=False)

    @classmethod
    def from_any(cls, config) -> "VerifierConfig":
        if config is None:
            return cls()
        if isinstance(config, cls):
            return config
        known = {k: v for k, v in dict(config).items() if k in cls.__dataclass_fields__}
        if "backends" in known:
            known["backends"] = tuple(known["backends"])
        return cls(**known)

    def sage_config(self) -> dict:
        return {
            "notebook_timeout": self.notebook_timeout,
            "check_timeout": self.check_timeout,
            "numeric_points": self.numeric_points,
            "interval_points": self.interval_points,
            "root_starts": self.root_starts,
            "backends": list(self.backends),
        }

    def load_calibration(self) -> dict:
        if self.calibration is not None:
            return self.calibration
        with open(self.calibration_path, encoding="utf-8") as f:
            return json.load(f)


def rates(calibration: dict, checker: str) -> tuple[float, float]:
    table = calibration.get("checkers", {})
    entry = table.get(checker) or table.get(checker.split(".")[0]) or calibration.get("default") or {}
    fp = min(max(float(entry.get("fp", 0.05)), 1e-6), 1 - 1e-6)
    fn = min(max(float(entry.get("fn", 0.2)), 1e-6), 1 - 1e-6)
    return fp, fn


def property_posteriors(required, evidence: list[Evidence], calibration: dict, prior: float) -> dict[str, float]:
    out = {}
    for prop in required:
        mine = [e for e in evidence if e.property == prop]
        if any(e.certain and e.verdict == "fail" for e in mine):
            out[prop] = 0.0
            continue
        if any(e.certain and e.verdict == "pass" for e in mine):
            out[prop] = 1.0
            continue
        odds = prior / (1 - prior)
        for e in mine:
            if e.verdict == "undecided":
                continue
            fp, fn = rates(calibration, e.checker)
            odds *= (1 - fn) / fp if e.verdict == "pass" else fn / (1 - fp)
        out[prop] = odds / (1 + odds)
    return out


def required_properties(kind_mod, claim: dict) -> tuple[str, ...]:
    fn = getattr(kind_mod, "required", None)
    if callable(fn):
        return tuple(fn(claim))
    return tuple(getattr(kind_mod, "REQUIRED", ()))


def _revision(kind_mod, evidence: list[Evidence]) -> str:
    fails = [e for e in evidence if e.verdict == "fail"]
    fails.sort(key=lambda e: (not e.certain, e.tier))
    if not fails:
        return ""
    e = fails[0]
    text = getattr(kind_mod, "PROPERTY_TEXT", {}).get(e.property, e.property)
    how = "proved" if e.certain else "indicated with high confidence"
    others = sorted({f.property for f in fails if f.property != e.property})
    extra = f" Other failing properties: {', '.join(others)}." if others else ""
    return (f"FINAL_ANSWER is incorrect: the property '{e.property}' ({text}) fails. "
            f"{e.detail}. This was {how} by the {e.checker} checker (tier T{e.tier}).{extra} "
            "Recompute FINAL_ANSWER from the problem; do not hard-code a value from this message.")


def aggregate(claim: dict, evidence: list[Evidence], config: VerifierConfig) -> Verdict:
    kind_mod = get_kind(claim.get("kind"))
    required = required_properties(kind_mod, claim)
    if any(e.certain and e.verdict == "fail" for e in evidence):
        return Verdict("incorrect", evidence, 0.0, _revision(kind_mod, evidence))
    if not required:
        return Verdict("unverifiable", evidence, None, "")
    posts = property_posteriors(required, evidence, config.load_calibration(), config.prior)
    if required and all(posts[p] == 1.0 for p in required):
        return Verdict("verified", evidence, 1.0, "")
    p = 1.0
    for prop in required:
        p *= posts[prop]
    p = round(p, 12)
    if p >= config.verify_threshold:
        return Verdict("verified", evidence, p, "")
    if p <= config.reject_threshold:
        return Verdict("incorrect", evidence, p, _revision(kind_mod, evidence))
    return Verdict("unverifiable", evidence, p, "")
