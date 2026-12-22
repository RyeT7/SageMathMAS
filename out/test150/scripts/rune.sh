# continuation of full150_v6d.sh: streamed requests also stalled with no end, so every request gets a hard
# deadline (OPENAI_DEADLINE, then a transient retry) and fewer B/SD processes share the degraded endpoint
cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8 OPENAI_TIMEOUT=240 OPENAI_STREAM=1 OPENAI_DEADLINE=300
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6
echo "V6E_START $(date)"
for i in 0 1; do $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/2 > $O/B.$i.log 2>&1 & done
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/3 > $O/SD.$i.log 2>&1 & done
wait; echo "RUN_DONE $(date)"
for i in 0 1; do $PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --shard $i/2 --retry-errors > $O/retry_B.$i.log 2>&1 & done
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --shard $i/3 --retry-errors > $O/retry_SD.$i.log 2>&1 & done
wait; echo "RETRY_DONE $(date)"
for c in P A B SD; do $PY -m evaluation.grade_answers --out $O/$c > $O/grade_$c.log 2>&1; done
$PY -m evaluation.grade_tolerant $O/P $O/A $O/B $O/SD > $O/grade_tolerant.log 2>&1
echo "ALLDONE $(date)"
