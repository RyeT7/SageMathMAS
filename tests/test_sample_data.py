from evaluation.sample_data import largest_remainder, sample


def _rec(pid, subject, topic, variant="v1"):
    return {"uid": f"{pid}_{variant}", "id": pid, "variant": variant, "subject": subject, "topic": topic}


def test_largest_remainder_sums_and_respects_caps():
    alloc = largest_remainder({"a": 652, "b": 967, "c": 295, "d": 453}, 100)
    assert sum(alloc.values()) == 100
    assert alloc == {"a": 28, "b": 41, "c": 12, "d": 19}
    assert largest_remainder({"a": 1, "b": 1}, 5) == {"a": 1, "b": 1}


def test_sample_uses_only_requested_variant_and_is_reproducible():
    recs = []
    for i in range(30):
        recs.append(_rec(f"A_{i:04d}", "A", "t1" if i < 20 else "t2"))
        recs.append(_rec(f"A_{i:04d}", "A", "t1" if i < 20 else "t2", "v2"))
    for i in range(10):
        recs.append(_rec(f"B_{i:04d}", "B", "t3"))
    recs.append(_rec("C_0000", "C", "t4", "v2"))

    chosen, subj, topics, missing = sample(recs, 8, 7, "v1")
    assert len(chosen) == 8
    assert all(r["variant"] == "v1" for r in chosen)
    assert len({r["id"] for r in chosen}) == 8
    assert subj == {"A": 6, "B": 2}
    assert missing == ["C_0000"]
    again, *_ = sample(recs, 8, 7, "v1")
    assert [r["uid"] for r in again] == [r["uid"] for r in chosen]


def test_exclude_ids_removes_every_variant_of_a_problem():
    recs = []
    for i in range(10):
        recs += [_rec(f"A_{i:04d}", "A", "t1"), _rec(f"A_{i:04d}", "A", "t1", "v2")]
    exclude = {"A_0000", "A_0001", "A_0002"}
    chosen, subj, topics, missing = sample(recs, 7, 1, "v1", exclude)
    assert len(chosen) == 7 and not {r["id"] for r in chosen} & exclude
    assert topics["A | t1"]["available"] == 7 and missing == []
    again, *_ = sample(recs, 7, 1, "v1", ())
    assert len(again) == 7
