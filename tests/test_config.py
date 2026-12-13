import pytest

from kmu_rag.config import BEST_RETRIEVAL, DEFAULT_PRESET, PRESETS, get_preset


def test_all_presets_present():
    assert set(PRESETS) == {"R0", "R1", "R2", "R3", "R4", "S0", "S1", "S2"}
    assert DEFAULT_PRESET == "S0"  # M5 switches to "S2"


def test_ablation_steps_change_one_flag_each():
    r = [PRESETS[f"R{i}"] for i in range(5)]
    assert (r[0].chunking, r[0].retrieval, r[0].rerank, r[0].embedding) == ("fixed", "dense", False, "base")
    assert r[1].chunking == "structure" and r[1].retrieval == "dense"
    assert r[2].retrieval == "hybrid" and r[2].rerank is False
    assert r[3].rerank is True and r[3].embedding == "base"
    assert r[4].embedding == "finetuned"
    assert all(not p.agents and not p.reflector and not p.web_search for p in r)


def test_s_presets():
    s0, s1, s2 = PRESETS["S0"], PRESETS["S1"], PRESETS["S2"]
    assert s0.source_types == ("pdf",) and s0.index_key() == "fixed-base" and not s0.agents
    best = PRESETS[BEST_RETRIEVAL]
    for s in (s1, s2):
        assert (s.chunking, s.retrieval, s.rerank, s.embedding) == (
            best.chunking, best.retrieval, best.rerank, best.embedding)
        assert s.agents and s.web_search
    assert not s1.reflector and s2.reflector


def test_get_preset_and_names():
    assert get_preset("R2").name == "R2"
    with pytest.raises(KeyError):
        get_preset("X9")
