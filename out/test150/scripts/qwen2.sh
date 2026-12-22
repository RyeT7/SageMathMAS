# Patient qwen finisher: wait out 429 (probe every 10 min), then judge only SD and A, 1 process 1 worker, loop until all valid, then 3-judge stats.
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6; L=$O/logs
K=$(grep -E "^NVDIA_KEY=" .env | cut -d= -f2- | tr -d "\"'\r")
missing() { n=0; for c in P B SD A; do for d in $O/$c/*/; do grep -q '"error": null' ${d}judge_qwen.json 2>/dev/null || n=$((n+1)); done; done; echo $n; }
for round in $(seq 1 24); do
  m=$(missing); echo "round $round $(date +%H:%M) missing=$m"
  [ "$m" = 0 ] && break
  code=$(curl -s -m 60 -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $K" -H "Content-Type: application/json" https://integrate.api.nvidia.com/v1/chat/completions -d '{"model":"qwen/qwen4-35b-a3b","messages":[{"role":"user","content":"Say OK"}],"max_tokens":10}')
  echo "probe $code"
  if [ "$code" = 200 ]; then
    for c in SD A P B; do
      $PY -u -m evaluation.judge --out $O/$c --tag qwen --profile QWEN --max-images 0 --workers 1 > $L/judge_${c}_qwen_r$round.log 2>&1
    done
  fi
  sleep 900
done
m=$(missing); echo "final missing=$m"
if [ "$m" = 0 ]; then
  $PY -m evaluation.stats --conditions P=$O/P,B=$O/B,SD=$O/SD,A=$O/A --judges grok,nemotron,qwen --problems $D --out $O/stats_3judges > $L/stats_3judges.log 2>&1
  echo "stats exit $?"
fi
echo QWEN2_DONE
