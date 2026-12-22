# Resume: grok+nemotron on all conditions (2 retry passes), kimi P alone (1 proc, avoids 429), then 2-judge stats.
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6; L=$O/logs
$PY -u -m evaluation.judge --out $O/P --tag kimi --profile KIMI --max-images 0 --workers 2 > $L/judge_P_kimi_5.log 2>&1 &
for pass in 8 9; do
  for t in grok nemotron; do
    for c in B SD A; do
      $PY -u -m evaluation.judge --out $O/$c --tag $t --profile $(echo $t | tr a-z A-Z) --max-images 0 --workers 2 > $L/judge_${c}_${t}_$pass.log 2>&1 &
    done
  done
  wait $(jobs -p | tail -n +2) 2>/dev/null
done
echo judged2
$PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,nemotron --problems $D --out $O/stats_2judges > $L/stats_2judges.log 2>&1
echo "stats exit $?"
echo JUDGE5_DONE
