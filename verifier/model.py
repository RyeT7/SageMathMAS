from __future__ import annotations

import json
import keyword
import re
from dataclasses import asdict, dataclass, field

KINDS = ("equality", "solution_set", "inequality_solution", "witness", "decomposition", "optimum", "inequality")
DOMAINS = ("real", "complex", "rational", "integer")
STATUSES = ("verified", "incorrect", "unverifiable", "execution_error", "claim_tampered", "format_error")
EVIDENCE_VERDICTS = ("pass", "fail", "undecided")

REQUIRED_PROPERTIES = {
    "equality": ("value",),
    "solution_set": ("soundness", "completeness"),
    "inequality_solution": ("soundness", "completeness"),
    "optimum": ("optimal", "points"),
    "inequality": ("truth",),
    "decomposition": ("recombines", "structure"),
}

ALLOWED_NAMES = (
    "sin", "cos", "tan", "cot", "sec", "csc",
    "asin", "acos", "atan", "acot", "asec", "acsc",
    "arcsin", "arccos", "arctan", "arccot", "arcsec", "arccsc", "atan2", "arctan2",
    "sinh", "cosh", "tanh", "coth", "sech", "csch",
    "asinh", "acosh", "atanh", "arcsinh", "arccosh", "arctanh",
    "exp", "log", "ln", "sqrt", "abs", "sign", "floor", "ceil",
    "factorial", "binomial", "gamma", "erf", "lambert_w",
    "real_part", "imag_part", "conjugate",
    "pi", "e", "I", "oo", "Infinity", "infinity",
)

IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FORBIDDEN = re.compile(r"__|[;`'\"\\@:{}$?#]|\blambda\b|\bimport\b")


@dataclass
class Evidence:
    checker: str
    tier: int
    verdict: str
    certain: bool
    detail: str
    property: str = ""


@dataclass
class Verdict:
    status: str
    evidence: list[Evidence] = field(default_factory=list)
    p_correct: float | None = None
    revision_instruction: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


def symbol_names(claim: dict) -> list[str]:
    names = list(claim.get("vars") or [])
    objects = claim.get("objects") or {}
    for key in ("unknowns",):
        for n in objects.get(key) or []:
            if n not in names:
                names.append(n)
    return names


def check_claim_string(s: str, allowed: set[str]) -> str | None:
    if not isinstance(s, str):
        return f"expected a string, got {type(s).__name__}"
    if len(s) > 4000:
        return "string longer than 4000 characters"
    m = _FORBIDDEN.search(s)
    if m:
        return f"forbidden token {m.group(0)!r} in {s!r}"
    for name in _TOKEN.findall(s):
        if name not in allowed:
            return f"symbol {name!r} is not allowed in {s!r}"
    return None


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


SUBTYPES = {
    "witness": ("property", ("eigenpair", "kernel_basis", "inverse", "linear_solution", "ode_solution", "basis_of_span")),
    "decomposition": ("type", ("factorization", "partial_fractions", "LU", "QR", "SVD", "diagonalization")),
}

MATRIX_KEYS = ("matrix", "target", "rhs", "vectors")
MAX_DIM = 12


def _entry_problem(v, key) -> str | None:
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        return f"objects.{key} entries must be strings or integers, got {type(v).__name__}"
    return None


def matrix_problem(value, key) -> str | None:
    if isinstance(value, str):
        return None
    if not isinstance(value, list) or not value:
        return f"objects.{key} must be a non-empty list"
    if all(not isinstance(r, list) for r in value):
        if len(value) > MAX_DIM:
            return f"objects.{key} has more than {MAX_DIM} entries"
        for v in value:
            err = _entry_problem(v, key)
            if err:
                return err
        return None
    if not all(isinstance(r, list) and r for r in value):
        return f"objects.{key} must be a list of non-empty rows"
    width = len(value[0])
    if any(len(r) != width for r in value):
        return f"objects.{key} has rows of different lengths"
    if len(value) > MAX_DIM or width > MAX_DIM:
        return f"objects.{key} is larger than {MAX_DIM}x{MAX_DIM}"
    for r in value:
        for v in r:
            err = _entry_problem(v, key)
            if err:
                return err
    return None


def extra_names(claim: dict) -> tuple[list[str], list[str]]:
    objects = claim.get("objects") or {}
    if claim.get("kind") == "witness" and objects.get("property") == "ode_solution":
        fn = objects.get("function")
        problems = []
        if not isinstance(fn, str) or not IDENTIFIER.match(fn) or keyword.iskeyword(fn) or fn in ALLOWED_NAMES \
                or fn == "diff" or fn in symbol_names(claim):
            problems.append(f"invalid ODE function name {fn!r}")
            return ["diff"], problems
        return ["diff", fn], problems
    return [], []


def validate_claim(claim: dict) -> list[str]:
    problems = []
    if not isinstance(claim, dict):
        return ["claim must be a JSON object"]
    for key in ("claim_id", "claim_hash", "kind", "domain", "vars", "objects"):
        if key not in claim:
            problems.append(f"missing field {key!r}")
    if problems:
        return problems
    if claim["kind"] not in KINDS:
        problems.append(f"unknown kind {claim['kind']!r}")
    if claim["domain"] not in DOMAINS:
        problems.append(f"unknown domain {claim['domain']!r}")
    if not isinstance(claim["objects"], dict):
        problems.append("objects must be a JSON object")
        return problems
    names = symbol_names(claim)
    for n in names:
        if not isinstance(n, str) or not IDENTIFIER.match(n) or keyword.iskeyword(n) or n in ALLOWED_NAMES:
            problems.append(f"invalid variable name {n!r}")
    sub_key, sub_values = SUBTYPES.get(claim["kind"], (None, ()))
    if sub_key and claim["objects"].get(sub_key) not in sub_values:
        problems.append(f"objects.{sub_key} must be one of {', '.join(sub_values)}")
    extra, extra_problems = extra_names(claim)
    problems.extend(extra_problems)
    for key in MATRIX_KEYS:
        if key in claim["objects"]:
            err = matrix_problem(claim["objects"][key], key)
            if err:
                problems.append(err)
    allowed = set(ALLOWED_NAMES) | set(names) | set(extra)
    skip = {"lhs_op", "dir", "property", "type", "sense"}
    to_check = [a for a in claim.get("assumptions") or []]
    for k, v in claim["objects"].items():
        if k in skip or k in ("unknowns",):
            continue
        to_check.extend(_strings(v))
    for s in to_check:
        err = check_claim_string(s, allowed)
        if err:
            problems.append(err)
    return problems
