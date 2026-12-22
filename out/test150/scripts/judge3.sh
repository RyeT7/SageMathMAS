# judge-only, one process per (judge, condition); pairwise paused by the user. Per-problem files make reruns resume.
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8 JUDGE_KIMI_TIMEOUT=300 JUDGE_KIMI_STREAM=1
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6; L=$O/logs
for pass in 4 5; do
  for t in grok kimi nemotron; do
    for c in P B SD A; do
      $PY -u -m evaluation.judge --out $O/$c --tag $t --profile $(echo $t | tr a-z A-Z) --max-images 0 --workers 2 > $L/judge_${c}_${t}_$pass.log 2>&1 &
    done
  done
  wait
done
echo judged
$PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,kimi,nemotron --problems $D --out $O/stats > $L/stats.log 2>&1
echo "stats exit $?"
echo JUDGE3_DONE
