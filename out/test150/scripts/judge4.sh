# grok+nemotron judges only (kimi hit 429 with parallel processes; kimi P still runs alone). Waits, retries errors, runs stats on two judges.
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6; L=$O/logs
while powershell.exe -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | Where-Object { \$_.CommandLine -like '*evaluation.judge*' -and \$_.CommandLine -notlike '*--tag kimi*' }) { exit 0 } else { exit 1 }" >/dev/null 2>&1; do sleep 60; done
echo "grok/nemotron judge loops done $(date)"
for pass in 6 7; do
  for t in grok nemotron; do
    for c in P B SD A; do
      $PY -u -m evaluation.judge --out $O/$c --tag $t --profile $(echo $t | tr a-z A-Z) --max-images 0 --workers 2 > $L/judge_${c}_${t}_$pass.log 2>&1 &
    done
  done
  wait
done
echo judged2
$PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,nemotron --problems $D --out $O/stats_2judges > $L/stats_2judges.log 2>&1
echo "stats exit $?"
echo JUDGE4_DONE
