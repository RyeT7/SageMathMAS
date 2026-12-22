import json
import os

import pytest

from evaluation import run_eval


def _problems(tmp_path, n=5):
    path = tmp_path / "all.jsonl"
    path.write_text("".join(json.dumps({"uid": f"P_{i}_v1", "id": f"P_{i}"}) + "\n" for i in range(n)),
                    encoding="utf-8")
    return path


def _fakes(rcs=None):
    """Record every call as (step, argv, JUDGE_PROFILE); rcs maps step name -> list of return codes."""
    calls, rcs = [], rcs or {}

    def make(name):
        def step(argv):
            calls.append((name, argv, argv[argv.index("--profile") + 1] if "--profile" in argv else None))
            queue = rcs.get(name)
            return queue.pop(0) if queue else 0
        return step

    return calls, {n: make(n) for n in ("run_batch", "grade_tolerant", "judge", "stats")}


def test_order_argv_and_subset(tmp_path, monkeypatch):
    monkeypatch.delenv("JUDGE_PROFILE", raising=False)
    calls, steps = _fakes()
    root = str(tmp_path / "root")
    assert run_eval.main(["--problems", str(_problems(tmp_path)), "--limit", "3", "--out-root", root,
                          "--judges", "grok,gemini", "--workers", "1"], steps=steps, sleep=lambda s: None) == 0
    subset = os.path.join(root, "problems.jsonl")
    rows = [json.loads(line) for line in open(subset, encoding="utf-8")]
    assert [r["uid"] for r in rows] == ["P_0_v1", "P_1_v1", "P_2_v1"]
    P, B, A = (os.path.join(root, x) for x in "PBA")
    assert [c[0] for c in calls] == ["run_batch"] * 3 + ["grade_tolerant"] * 3 + ["judge"] * 6 + ["stats"]
    rb = sorted((c[1] for c in calls[:3]), key=lambda a: a[a.index("--system") + 1], reverse=True)
    assert all(a[a.index("--shard") + 1] == "0/1" for a in rb)
    assert all(a[a.index("--problems") + 1] == subset for a in rb)
    assert rb[0][rb[0].index("--system") + 1] == "pipeline" and rb[0][rb[0].index("--out") + 1] == P
    assert rb[1][rb[1].index("--system") + 1] == "baseline" and rb[1][rb[1].index("--claims-from") + 1] == P
    assert rb[1][rb[1].index("--out") + 1] == B and "--wait-claims" in rb[1]
    assert rb[2][rb[2].index("--system") + 1] == "ablation" and rb[2][rb[2].index("--out") + 1] == A
    assert sorted(c[1][1] for c in calls[3:6]) == sorted([P, B, A])
    assert os.path.exists(os.path.join(P, ".done"))
    judges = calls[6:12]
    assert sorted((c[2], c[1][c[1].index("--tag") + 1]) for c in judges) == sorted(
        [("GROK", "grok"), ("GEMINI", "gemini")] * 3)
    assert all(c[1][c[1].index("--max-images") + 1] == "0" for c in judges)
    assert sorted(c[1][c[1].index("--out") + 1] for c in judges) == sorted([P, P, B, B, A, A])
    stats = calls[-1][1]
    assert stats[stats.index("--conditions") + 1] == f"P={P},B={B},A={A}"
    assert stats[stats.index("--judges") + 1] == "grok,gemini"
    assert stats[stats.index("--problems") + 1] == subset


def test_transient_is_retried_with_backoff(tmp_path):
    calls, steps = _fakes({"grade_tolerant": [1, 1]})
    sleeps = []
    assert run_eval.main(["--problems", str(_problems(tmp_path)), "--out-root", str(tmp_path / "r"),
                          "--judges", "grok"], steps=steps, sleep=sleeps.append) == 0
    names = [c[0] for c in calls]
    assert names.count("grade_tolerant") == 5 and names[-1] == "stats"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] > 0
    assert "--retry-errors" in calls[0][1]


def test_non_transient_stops_after_max_passes(tmp_path):
    calls, steps = _fakes()
    base = steps["run_batch"]
    steps["run_batch"] = lambda argv: 2 if argv[argv.index("--system") + 1] == "pipeline" else base(argv)
    with pytest.raises(SystemExit) as exc:
        run_eval.main(["--problems", str(_problems(tmp_path)), "--out-root", str(tmp_path / "r"),
                       "--max-passes", "2", "--workers", "1"], steps=steps, sleep=lambda s: None)
    assert "run_batch P 1/1" in str(exc.value) and "Rerun" in str(exc.value)
    assert [c[0] for c in calls] == ["run_batch"] * 2 and "grade_tolerant" not in [c[0] for c in calls]


def test_system_exit_from_step_counts_as_non_transient(tmp_path):
    calls, steps = _fakes()
    steps["stats"] = lambda argv: (_ for _ in ()).throw(SystemExit("missing results"))
    with pytest.raises(SystemExit) as exc:
        run_eval.main(["--problems", str(_problems(tmp_path)), "--out-root", str(tmp_path / "r"),
                       "--max-passes", "1", "--judges", "grok"], steps=steps, sleep=lambda s: None)
    assert "stats" in str(exc.value)


def test_failing_judge_does_not_stop_others_and_is_reported(tmp_path):
    calls, steps = _fakes()
    base = steps["judge"]
    steps["judge"] = lambda argv: 2 if "KIMI" in argv else base(argv)
    with pytest.raises(SystemExit) as exc:
        run_eval.main(["--problems", str(_problems(tmp_path)), "--out-root", str(tmp_path / "r"),
                       "--max-passes", "1", "--judges", "grok,kimi"], steps=steps, sleep=lambda s: None)
    assert "judge P kimi" in str(exc.value) and "Rerun" in str(exc.value)
    assert [c[2] for c in calls if c[0] == "judge"] == ["GROK"] * 3
    assert "stats" not in [c[0] for c in calls]
