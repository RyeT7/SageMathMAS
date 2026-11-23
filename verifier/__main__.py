from __future__ import annotations

import argparse
import importlib
import json
import sys

from . import notebook_code, verify


def _load_runner(spec: str | None):
    if not spec:
        return None
    module, _, attr = spec.partition(":")
    if not attr:
        raise SystemExit("--runner must look like module:function")
    return getattr(importlib.import_module(module), attr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m verifier", description="Verify a notebook against a FormalClaim.")
    ap.add_argument("claim", help="FormalClaim JSON file")
    ap.add_argument("notebook", help=".ipynb notebook, or a .sage/.py file with the notebook code")
    ap.add_argument("--runner", help="runner as module:function, e.g. sagecell_client:sagecell_runner (default: local Sage)")
    ap.add_argument("--config", help="JSON file with VerifierConfig overrides")
    args = ap.parse_args(argv)
    with open(args.claim, encoding="utf-8") as f:
        claim = json.load(f)
    if args.notebook.endswith(".ipynb"):
        code = notebook_code(args.notebook)
    else:
        with open(args.notebook, encoding="utf-8") as f:
            code = f.read()
    config = None
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            config = json.load(f)
    verdict = verify(claim, code, runner=_load_runner(args.runner), config=config)
    sys.stdout.write(verdict.to_json() + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
