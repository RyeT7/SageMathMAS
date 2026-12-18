from __future__ import annotations

import json
import secrets

from .aggregate import VerifierConfig, aggregate
from .claim_hash import compute_claim_hash, hash_matches, seal
from .kinds import get_kind, implemented_kinds
from .model import Evidence, Verdict, validate_claim
from .runner import Runner, build_script, host_timeout, local_runner, parse_output

__all__ = ["verify", "verify_ipynb", "notebook_code", "new_claim", "seal", "compute_claim_hash", "hash_matches",
           "implemented_kinds", "Verdict", "Evidence", "VerifierConfig", "local_runner", "Runner"]


def _note(checker: str, detail: str, prop: str = "") -> Evidence:
    return Evidence(checker, -1, "undecided", False, detail, prop)


def new_claim(kind: str, objects: dict, *, vars=(), domain: str = "real", assumptions=(),
              claim_id: str = "claim") -> tuple[dict, list[str]]:
    mod = get_kind(kind)
    fmt = getattr(mod, "answer_format", None)
    try:
        answer_format = fmt(objects) if callable(fmt) else getattr(mod, "ANSWER_FORMAT", "")
    except Exception:
        answer_format = ""
    claim = seal({
        "claim_id": claim_id,
        "kind": kind,
        "domain": domain,
        "vars": list(vars),
        "assumptions": list(assumptions),
        "objects": objects,
        "answer_format": answer_format,
    })
    problems = validate_claim(claim)
    if mod is None:
        problems.append(f"no checkers are implemented for kind {kind!r}")
    return claim, problems


def verify(claim: dict, notebook_code: str, *, runner: Runner | None = None, config=None) -> Verdict:
    cfg = VerifierConfig.from_any(config)
    if not isinstance(claim, dict) or not hash_matches(claim):
        return Verdict("claim_tampered", [_note("claim_hash", "claim_hash is missing or does not match the claim")],
                       None, "The FormalClaim changed after it was sealed. Regenerate the claim; do not edit it.")
    problems = validate_claim(claim)
    if problems:
        return Verdict("unverifiable", [_note("claim", "; ".join(problems))], None, "")
    if get_kind(claim["kind"]) is None:
        return Verdict("unverifiable", [_note("claim", f"no checkers are implemented for kind {claim['kind']!r}")],
                       None, "")
    run = runner or local_runner()
    run_token = secrets.token_hex(8)
    script = build_script(claim, notebook_code, cfg.sage_config(), run_token)
    try:
        out, err = run(script, host_timeout(claim, cfg.sage_config()))
    except Exception as ex:
        return Verdict("unverifiable", [_note("runner", f"the Sage runner failed: {type(ex).__name__}: {ex}")], None, "")
    res = parse_output(out, err, run_token)
    if res.notebook_error:
        return Verdict("execution_error", [_note("notebook", res.notebook_error)], None,
                       f"The notebook code raised an error: {res.notebook_error}. Fix the code so every cell runs.")
    if not res.notebook_ok:
        if res.host_timeout:
            return Verdict("execution_error", [_note("notebook", "the run exceeded the host timeout")], None,
                           "The notebook did not finish in time. Remove infinite loops and expensive computations.")
        return Verdict("unverifiable", [_note("runner", "no notebook result: " + (res.stderr[-500:] or "no output"))],
                       None, "")
    if res.format_error:
        fmt = claim.get("answer_format") or ""
        return Verdict("format_error", [_note("format", res.format_error)], None,
                       f"FINAL_ANSWER is malformed: {res.format_error}." + (f" Required form: {fmt}." if fmt else ""))
    if res.shape_error:
        return Verdict("unverifiable", [_note("shape", res.shape_error)], None, "")
    if res.claim_error:
        return Verdict("unverifiable", [_note("claim", res.claim_error)], None, "")
    evidence = list(res.evidence)
    if not res.done:
        evidence.append(_note("runner", "the verifier script stopped early: " + (res.stderr[-300:] or "no error output")))
    return aggregate(claim, evidence, cfg)


def notebook_code(ipynb_path: str) -> str:
    with open(ipynb_path, encoding="utf-8") as f:
        nb = json.load(f)
    cells = []
    for c in nb.get("cells", []):
        if c.get("cell_type") != "code":
            continue
        src = c.get("source", "")
        cells.append("".join(src) if isinstance(src, list) else src)
    return "\n\n".join(cells)


def verify_ipynb(claim: dict, ipynb_path: str, **kw) -> Verdict:
    return verify(claim, notebook_code(ipynb_path), **kw)
