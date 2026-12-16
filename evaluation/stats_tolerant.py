"""evaluation.stats on grades_tolerant.jsonl instead of grades.jsonl; stats.py itself is frozen and unchanged.

Same arguments as evaluation.stats, e.g.
python -m evaluation.stats_tolerant --conditions P=out/test150/P,... --judges grok,kimi,nemotron --out out/test150/stats_tolerant
"""
import os

from evaluation import stats

_read = stats.read_jsonl


def _tolerant(path):
    if os.path.basename(path) == "grades.jsonl":
        path = os.path.join(os.path.dirname(path), "grades_tolerant.jsonl")
    return _read(path)


stats.read_jsonl = _tolerant

if __name__ == "__main__":
    raise SystemExit(stats.main())
