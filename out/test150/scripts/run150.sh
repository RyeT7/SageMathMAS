cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
mkdir -p out/test150/P out/test150/B out/test150/SD
for i in 0 1 2 3; do $PY -m evaluation.run_batch --problems $D --out out/test150/P --shard $i/4 > out/test150/P.$i.log 2>&1 & done
$PY -m evaluation.run_batch --problems $D --system baseline --claims-from out/test150/P --wait-claims --out out/test150/B > out/test150/B.log 2>&1 &
$PY -m evaluation.run_batch --problems $D --system repair --claims-from out/test150/P --wait-claims --out out/test150/SD > out/test150/SD.log 2>&1 &
wait
echo ALL DONE
