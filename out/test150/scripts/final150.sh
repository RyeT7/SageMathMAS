cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8 JUDGE_KIMI_TIMEOUT=300 JUDGE_KIMI_STREAM=1
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150; L=$O/logs
until [ -f $O/A.done ]; do sleep 120; done
mkdir -p $L $O/pairwise/PvB $O/pairwise/PvSD $O/stats
# one retry pass for infrastructure errors only; crashed notebooks are outcomes (same frozen code)
for i in 0 1 2 3; do $PY -m evaluation.run_batch --problems $D --out $O/P --shard $i/4 --retry-errors > $L/retry_P.$i.log 2>&1 & done; wait
$PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --retry-errors > $L/retry_B.log 2>&1 &
$PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --retry-errors > $L/retry_SD.log 2>&1 &
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system ablation --out $O/A --shard $i/3 --retry-errors > $L/retry_A.$i.log 2>&1 & done
wait
for c in P B SD A; do $PY -m evaluation.grade_answers --out $O/$c > $L/grade_$c.log 2>&1; done
echo graded
for pass in 1 2 3; do
  # one process per judge, conditions in sequence: 3 judge + 3 pairwise processes keeps memory low
  for t in grok kimi nemotron; do
    ( for c in P B SD A; do $PY -u -m evaluation.judge --out $O/$c --tag $t --profile $(echo $t | tr a-z A-Z) --max-images 0 --workers 2 > $L/judge_${c}_${t}_$pass.log 2>&1; done ) &
  done
  for t in grok kimi nemotron; do
    ( for pair in B SD; do JUDGE_PROFILE=$(echo $t | tr a-z A-Z) $PY -u -m evaluation.pairwise --a $O/P --b $O/$pair --tag $t --out $O/pairwise/Pv$pair > $L/pairwise_Pv${pair}_${t}_$pass.log 2>&1; done ) &
  done
  wait
done
echo judged
$PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,kimi,nemotron --problems $D --out $O/stats > $L/stats.log 2>&1
echo "stats exit $?"
$PY - > $O/stats/pairwise_summary.txt 2>&1 <<'PY'
import json, glob, os
from math import comb
for f in sorted(glob.glob('out/test150/pairwise/*/pairwise_*.jsonl')):
    rows = [json.loads(l) for l in open(f, encoding='utf-8') if l.strip()]
    ok = [r for r in rows if not r['error']]
    w = sum(r['final'] == 'A' for r in ok); l = sum(r['final'] == 'B' for r in ok); t = len(ok) - w - l
    n = w + l
    p = min(1.0, 2 * sum(comb(n, k) for k in range(max(w, l), n + 1)) / 2**n) if n else 1.0
    cons = sum(r['consistent'] for r in ok) / len(ok) if ok else 0
    print(f"{os.path.basename(os.path.dirname(f))} {os.path.basename(f)}: P wins {w}, P loses {l}, ties {t}, errors {len(rows)-len(ok)}, consistency {cons:.2f}, sign test p={p:.4f}")
PY
echo ALLDONE
