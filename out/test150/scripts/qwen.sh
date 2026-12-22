# qwen as third judge (kimi dropped: 429). 2 processes at a time (memory), 2 passes to retry errors, then 3-judge stats.
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6; L=$O/logs
for pass in 1 2; do
  for pair in "P B" "SD A"; do
    for c in $pair; do
      $PY -u -m evaluation.judge --out $O/$c --tag qwen --profile QWEN --max-images 0 --workers 2 > $L/judge_${c}_qwen_$pass.log 2>&1 &
    done
    wait
  done
done
echo judged_qwen
$PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,nemotron,qwen --problems $D --out $O/stats_3judges > $L/stats_3judges.log 2>&1
echo "stats exit $?"
echo QWEN_DONE
