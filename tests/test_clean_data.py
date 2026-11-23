import json

from evaluation.clean_data import build_singular_map, clean, exclusion_reasons, rejoin_phrases, split_keywords


def _item(pid, problem, answers, types=None, keywords=None):
    types = types or ["NV"] * len(answers)
    it = {"id": pid, "subject": "S", "topic": "T", "subtopic": "U", "level": "2", "keywords": keywords or []}
    for v in ("v1", "v2", "v3"):
        it[f"problem_{v}"] = problem.replace("{v}", v)
        it[f"answer_{v}"] = answers
        it[f"answer_type_{v}"] = types
        it[f"options_{v}"] = [[] for _ in answers]
    return it


def test_split_keywords_handles_broken_quoting():
    assert split_keywords(["critical points' 'minimum' 'maximum", "Extrema"]) == [
        "critical points", "minimum", "maximum", "extrema"]
    assert split_keywords(["differential equation' 'separable' 'initial"]) == [
        "differential equation", "separable", "initial"]
    assert split_keywords(["surfaces' curves", "L'Hopital's Rule", "Green's theorem"]) == [
        "surfaces", "curves", "l'hopital's rule", "green's theorem"]
    assert split_keywords(["differantial equations"]) == ["differential equations"]


def test_rejoin_phrases_uses_known_phrases_only():
    phrases = {"differential equation", "partial differential equation"}
    assert rejoin_phrases(["pde", "partial", "differential", "equation", "heat equation"], phrases) == [
        "pde", "partial differential equation", "heat equation"]
    assert rejoin_phrases(["initial", "value"], phrases) == ["initial", "value"]


def test_singular_map_only_maps_to_existing_words():
    m = build_singular_map({"derivatives", "derivative", "series", "sequences", "calculus"})
    assert m == {"derivatives": "derivative"}


def test_exclusion_rules():
    assert exclusion_reasons("x=[ANS]", ["1"], ["NV"], [[]]) == []
    assert "blank_count_mismatch" in exclusion_reasons("x=[ANS] y=[ANS]", ["1"], ["NV"], [[]])
    assert "scrape_artifact:row_op_residue" in exclusion_reasons("T=-3*R1+R3-3*R1+R3 [ANS]", ["1"], ["NV"], [[]])
    assert "needs_missing_figure" in exclusion_reasons("Using the graph shown below, f(2)=[ANS]", ["1"], ["NV"], [[]])
    assert "choice_without_options" in exclusion_reasons("Pick [ANS]", ["A"], ["MCS"], [[]])


def test_clean_flattens_variants_and_dedupes(tmp_path):
    data = [
        _item("P_0000", "Find {v}: [ANS]", ["1"], keywords=["calculus", "taylor series"]),
        _item("P_0001", "Same text [ANS]", ["2"]),
        _item("P_0002", "Broken [ANS] [ANS]", ["3"]),
    ]
    (tmp_path / "S.json").write_text(json.dumps(data), encoding="utf-8")
    items, kept, excluded = clean(str(tmp_path))
    uids = [r["uid"] for r in kept]
    assert uids == ["P_0000_v1", "P_0000_v2", "P_0000_v3", "P_0001_v1"]
    assert kept[0]["keywords_specific"] == ["taylor series"]
    assert kept[0]["level"] == 2
    reasons = {r["uid"]: r["exclusion_reasons"] for r in excluded}
    assert reasons["P_0001_v2"] == ["duplicate_of:P_0001_v1"]
    assert reasons["P_0002_v1"] == ["blank_count_mismatch"]
