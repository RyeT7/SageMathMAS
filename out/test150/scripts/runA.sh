cd /c/Tugas/Pre-Thesis/SageMathMAS
export OPENAI_MODEL=gpt-6-luna PYTHONIOENCODING=utf-8
PY=/c/Users/Dricz/miniconda3/envs/pre-thesis/python.exe
D=test_data/test_data_test150/problems.jsonl
mkdir -p out/test150/A
rm -f out/test150/A.done
for i in 0 1 2; do $PY -m evaluation.run_batch --problems $D --system ablation --out out/test150/A --shard $i/3 > out/test150/A.$i.log 2>&1 & done
wait
touch out/test150/A.done
echo A DONE
