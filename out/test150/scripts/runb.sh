# continuation of full150_v6.sh: the single B and SD processes hung on an API call with no output for hours,
# so B and SD run sharded, every shard under a time limit, with a second pass that resumes what a limit cut off
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6
echo "V6B_START $(date)"
for i in 0 1 2; do timeout 3h $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/3 > $O/B.$i.log 2>&1 & done
for i in 0 1 2 3 4; do timeout 3h $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/5 > $O/SD.$i.log 2>&1 & done
timeout 1h $PY -m evaluation.run_batch --problems $D --out $O/P --retry-errors > $O/retry_P.log 2>&1 &
# the A shard that is still running from the first chain must finish before A is retried
while powershell.exe -NoProfile -Command "if (Get-Process -Id 4512 -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"; do sleep 60; done
timeout 2h $PY -m evaluation.run_batch --problems $D --system ablation --out $O/A --retry-errors > $O/retry_A.log 2>&1 &
wait; echo "RUN_DONE $(date)"
for i in 0 1 2; do timeout 2h $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/3 --retry-errors > $O/retry_B.$i.log 2>&1 & done
for i in 0 1 2 3 4; do timeout 2h $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/5 --retry-errors > $O/retry_SD.$i.log 2>&1 & done
wait; echo "RETRY_DONE $(date)"
for c in P A B SD; do $PY -m evaluation.grade_answers --out $O/$c > $O/grade_$c.log 2>&1; done
$PY -m evaluation.grade_tolerant $O/P $O/A $O/B $O/SD > $O/grade_tolerant.log 2>&1
echo "ALLDONE $(date)"
