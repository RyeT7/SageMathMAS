from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Callable

from .checkers import LADDER
from .checkers.base import SAGE_PRELUDE, SAGE_SETUP
from .claim_hash import canonical_json
from .kinds import get_kind
from .model import ALLOWED_NAMES, Evidence

Runner = Callable[[str, float], "tuple[str, str]"]

HOST_TIMEOUT = "__HOST_TIMEOUT__"

NOTEBOOK_BLOCK = r'''
_NB = {}
exec('from sage.all import *', _NB)
_NB_OK = False
FINAL_ANSWER = None
CERTIFICATE = None
class _Sink(_io.StringIO):
    def __init__(self, real):
        _io.StringIO.__init__(self)
        self._real = real
    def __getattr__(self, name):
        return getattr(self._real, name)
try:
    with _ctx.redirect_stdout(_Sink(_sys.stdout)):
        with _timed(float(_CFG['notebook_timeout'])):
            exec(compile(_preparse(_NOTEBOOK), '<notebook>', 'exec'), _NB)
    _NB_OK = True
    _emit('NBOK')
except (_Timeout, KeyboardInterrupt):
    _emit('NBERR', 'Timeout: the notebook did not finish within %g s' % float(_CFG['notebook_timeout']))
except BaseException as _ex:
    _emit('NBERR', '%s: %s' % (type(_ex).__name__, str(_ex)[:500]))

if _NB_OK:
    if 'FINAL_ANSWER' not in _NB:
        _emit('FORMAT', 'FINAL_ANSWER is not defined: the last code cell must assign FINAL_ANSWER')
    else:
        FINAL_ANSWER = _NB['FINAL_ANSWER']
        CERTIFICATE = _NB.get('CERTIFICATE', None)
        try:
            with _timed(float(_CFG['check_timeout'])):
                _setup_assumptions()
                __FORMAT_FN__()
            _ST['go'] = True
        except _FormatError as _ex:
            # a readable value in another shape says nothing about the answer: the claim cannot judge it
            _emit('FORMAT' if FINAL_ANSWER is None or isinstance(FINAL_ANSWER, (str, bytes)) else 'SHAPE', str(_ex))
        except _ClaimError as _ex:
            _emit('CLAIM', str(_ex))
        except (_Timeout, KeyboardInterrupt):
            _emit('CLAIM', 'preparing the claim and FINAL_ANSWER timed out')
        except Exception as _ex:
            _emit('FORMAT', 'FINAL_ANSWER could not be interpreted: %s: %s' % (type(_ex).__name__, str(_ex)[:300]))
'''

_PARSE_GUARD = r'''
_parse_raw = _parse
def _parse(s, extra=None):
    try:
        return _parse_raw(s, extra)
    except _ClaimError:
        raise
    except Exception as ex:
        raise _ClaimError('could not parse claim string %r: %s' % (str(s), ex))
'''

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


@dataclass
class RunResult:
    notebook_ok: bool = False
    notebook_error: str = ""
    format_error: str = ""
    shape_error: str = ""
    claim_error: str = ""
    evidence: list[Evidence] = field(default_factory=list)
    done: bool = False
    host_timeout: bool = False
    stderr: str = ""


def check_calls(claim: dict) -> list[str]:
    return [c.sage_code(claim) for c in LADDER if c.applies(claim)]


def build_script(claim: dict, notebook_code: str, cfg: dict, run_token: str) -> str:
    kind = get_kind(claim["kind"])
    header = (
        f"_RUN_TOKEN = {run_token!r}\n"
        f"_CLAIM_JSON = {canonical_json(claim)!r}\n"
        f"_CFG_JSON = {json.dumps(cfg, sort_keys=True)!r}\n"
        f"_ALLOWED_JSON = {json.dumps(list(ALLOWED_NAMES))!r}\n"
        f"_NOTEBOOK = {notebook_code or 'pass'!r}\n"
    )
    return (header + SAGE_PRELUDE + _PARSE_GUARD + SAGE_SETUP + kind.SAGE
            + NOTEBOOK_BLOCK.replace("__FORMAT_FN__", kind.FORMAT_FN)
            + "".join(check_calls(claim)) + "_emit('DONE')\n")


def host_timeout(claim: dict, cfg: dict) -> float:
    n = 0
    for c in LADDER:
        if not c.applies(claim):
            continue
        for line in c.sage_code(claim).splitlines():
            n += len(cfg["backends"]) if line.rstrip().endswith(", 0.0)") else 1
    return float(cfg["notebook_timeout"]) + float(cfg["check_timeout"]) * (n + 1) + 60.0


def parse_output(out: str, err: str, run_token: str) -> RunResult:
    out = _ANSI.sub("", out or "")
    err = _ANSI.sub("", err or "")
    r = RunResult(stderr=err[-2000:], host_timeout=HOST_TIMEOUT in err)
    prefix = re.compile(r"^__([A-Z]+)_" + re.escape(run_token) + r"__\|?(.*)$")
    for line in out.splitlines():
        m = prefix.match(line)
        if not m:
            continue
        tag, rest = m.group(1), m.group(2)
        if tag == "NBOK":
            r.notebook_ok = True
        elif tag == "NBERR":
            r.notebook_error = rest
        elif tag == "FORMAT":
            r.format_error = rest
        elif tag == "SHAPE":
            r.shape_error = rest
        elif tag == "CLAIM":
            r.claim_error = rest
        elif tag == "DONE":
            r.done = True
        elif tag == "CHECK":
            parts = rest.split("|", 5)
            if len(parts) < 6:
                continue
            checker, tier, prop, verdict, certain, detail = parts
            try:
                tier_i = int(tier)
            except ValueError:
                continue
            if verdict not in ("pass", "fail", "undecided"):
                continue
            r.evidence.append(Evidence(checker, tier_i, verdict, certain == "C", detail, prop))
    return r


_LOCAL_DRIVER = r'''
import sys
try:
    from sage.all import *
except ImportError:
    from sage.all__sagemath_symbolics import *
from sage.repl.preparse import preparse_file
src = open(sys.argv[1], encoding="utf-8").read()
exec(compile(preparse_file(src), "<verifier>", "exec"), globals())
'''


def local_runner(command: list[str] | None = None) -> Runner:
    cmd = list(command or [os.environ.get("VERIFIER_SAGE_PYTHON") or sys.executable])

    def run(script: str, timeout: float) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as d:
            src, drv = os.path.join(d, "check.sage"), os.path.join(d, "driver.py")
            with open(src, "w", encoding="utf-8") as f:
                f.write(script)
            with open(drv, "w", encoding="utf-8") as f:
                f.write(_LOCAL_DRIVER)
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            try:
                p = subprocess.run(cmd + [drv, src], capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=timeout, env=env, cwd=d)
                return p.stdout, p.stderr
            except subprocess.TimeoutExpired as e:
                out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
                return out, HOST_TIMEOUT
    return run
