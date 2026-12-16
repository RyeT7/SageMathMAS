import argparse
import collections
import json
import os
import random


def largest_remainder(counts, total):
    population = sum(counts.values())
    if population == 0 or total <= 0:
        return {k: 0 for k in counts}
    total = min(total, population)
    quotas = {k: total * n / population for k, n in counts.items()}
    alloc = {k: min(int(q), counts[k]) for k, q in quotas.items()}
    order = sorted(counts, key=lambda k: (-(quotas[k] - int(quotas[k])), -counts[k], str(k)))
    i = 0
    while sum(alloc.values()) < total:
        k = order[i % len(order)]
        if alloc[k] < counts[k]:
            alloc[k] += 1
        i += 1
    return alloc


def load_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def sample(records, n, seed, variant, exclude_ids=()):
    exclude_ids = set(exclude_ids)
    records = [r for r in records if r["id"] not in exclude_ids]
    pool = [r for r in records if r["variant"] == variant]
    ids_all = {r["id"] for r in records}
    ids_pool = {r["id"] for r in pool}
    by_subject = collections.defaultdict(list)
    for r in pool:
        by_subject[r["subject"]].append(r)
    subject_alloc = largest_remainder({s: len(v) for s, v in by_subject.items()}, n)

    rng = random.Random(seed)
    chosen, topic_alloc = [], {}
    for subject in sorted(by_subject):
        by_topic = collections.defaultdict(list)
        for r in by_subject[subject]:
            by_topic[r["topic"]].append(r)
        alloc = largest_remainder({t: len(v) for t, v in by_topic.items()}, subject_alloc[subject])
        for topic in sorted(by_topic):
            group = sorted(by_topic[topic], key=lambda r: r["uid"])
            picked = rng.sample(group, alloc[topic]) if alloc[topic] else []
            chosen.extend(sorted(picked, key=lambda r: r["uid"]))
            topic_alloc[f"{subject} | {topic}"] = {"available": len(group), "sampled": alloc[topic]}
    chosen.sort(key=lambda r: r["uid"])
    return chosen, subject_alloc, topic_alloc, sorted(ids_all - ids_pool)


def report(chosen, subject_alloc, topic_alloc, missing_variant, args, n_pool, n_excluded=0):
    return {
        "source": args.src,
        "variant": args.variant,
        "seed": args.seed,
        "requested": args.n,
        "sampled": len(chosen),
        "pool_size": n_pool,
        "excluded_paths": args.exclude,
        "excluded_ids": n_excluded,
        "problems_without_this_variant": missing_variant,
        "by_subject": subject_alloc,
        "by_subject_topic": topic_alloc,
        "topics_with_no_sample": [k for k, v in topic_alloc.items() if v["sampled"] == 0],
        "level": dict(sorted(collections.Counter(str(r["level"]) for r in chosen).items())),
        "blanks_per_problem": dict(sorted(collections.Counter(min(r["n_blanks"], 7) for r in chosen).items())),
        "answer_types": dict(collections.Counter(t for r in chosen for t in r["answer_types"]).most_common()),
        "warnings": dict(collections.Counter(w for r in chosen for w in r.get("warnings", [])).most_common()),
        "without_specific_keywords": sum(1 for r in chosen if not r["keywords_specific"]),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join("test_data_clean", "problems.jsonl"))
    ap.add_argument("--out", default="test_data_sample")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--variant", default="v1")
    ap.add_argument("--exclude", action="append", default=[],
                    help="jsonl of problems whose ids are left out (repeatable); excludes every variant of them")
    args = ap.parse_args(argv)

    records = load_jsonl(args.src)
    exclude_ids = {r["id"] for path in args.exclude for r in load_jsonl(path)}
    chosen, subject_alloc, topic_alloc, missing = sample(records, args.n, args.seed, args.variant, exclude_ids)
    n_pool = sum(1 for r in records if r["variant"] == args.variant and r["id"] not in exclude_ids)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "problems.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for r in chosen:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    rep = report(chosen, subject_alloc, topic_alloc, missing, args, n_pool, len(exclude_ids))
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
