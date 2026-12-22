cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
O=out/test150/full_v6
# do not compete with the full_v5 retry for the API
until grep -q ALLDONE out/test150/full_v5/chain.log; do sleep 60; done
echo "START $(date)"
mkdir -p $O/P $O/A $O/B $O/SD
for i in 0 1 2 3 4; do $PY -m evaluation.run_batch --problems $D --out $O/P --shard $i/5 > $O/P.$i.log 2>&1 & done
for i in 0 1; do $PY -m evaluation.run_batch --problems $D --system ablation --out $O/A --shard $i/2 > $O/A.$i.log 2>&1 & done
$PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --wait-claims --out $O/B > $O/B.log 2>&1 &
$PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --wait-claims --out $O/SD > $O/SD.log 2>&1 &
wait; echo "RUN_DONE $(date)"
# one retry pass for infrastructure errors only
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --out $O/P --shard $i/3 --retry-errors > $O/retry_P.$i.log 2>&1 & done
$PY -m evaluation.run_batch --problems $D --system ablation --out $O/A --retry-errors > $O/retry_A.log 2>&1 &
$PY -m evaluation.run_batch --problems $D --system baseline --claims-from $O/P --out $O/B --retry-errors > $O/retry_B.log 2>&1 &
$PY -m evaluation.run_batch --problems $D --system repair --claims-from $O/P --out $O/SD --retry-errors > $O/retry_SD.log 2>&1 &
wait; echo "RETRY_DONE $(date)"
for c in P A B SD; do $PY -m evaluation.grade_answers --out $O/$c > $O/grade_$c.log 2>&1; done
$PY -m evaluation.grade_tolerant $O/P $O/A $O/B $O/SD > $O/grade_tolerant.log 2>&1
echo "ALLDONE $(date)"
