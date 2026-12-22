# continuation of full150_v6c.sh: the Azure gateway holds long non-streamed replies until timeout,
# so B and SD stream their completions (OPENAI_STREAM=1); P and A are finished apart from the P retry
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8 OPENAI_TIMEOUT=240 OPENAI_STREAM=1
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6
echo "V6D_START $(date)"
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/3 > $O/B.$i.log 2>&1 & done
for i in 0 1 2 3 4; do $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/5 > $O/SD.$i.log 2>&1 & done
wait
# the P retry started by full150_v6b.sh
while powershell.exe -NoProfile -Command "if (Get-Process -Id 23316 -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"; do sleep 60; done
echo "RUN_DONE $(date)"
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/3 --retry-errors > $O/retry_B.$i.log 2>&1 & done
for i in 0 1 2 3 4; do $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/5 --retry-errors > $O/retry_SD.$i.log 2>&1 & done
wait; echo "RETRY_DONE $(date)"
for c in P A B SD; do $PY -m evaluation.grade_answers --out $O/$c > $O/grade_$c.log 2>&1; done
$PY -m evaluation.grade_tolerant $O/P $O/A $O/B $O/SD > $O/grade_tolerant.log 2>&1
echo "ALLDONE $(date)"
