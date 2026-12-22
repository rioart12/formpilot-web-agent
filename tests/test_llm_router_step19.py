"""
Step 19 Test Suite: Smart LLM Router and Typo/Slang Normalization.
Tests FastPath, Deterministic, LLM routing, and ambiguity clarification.
"""

import pytest

from agent.language.llm_router import RouteType, SmartLLMRouter


@pytest.fixture
def router():
    return SmartLLMRouter()


def test_smart_router_fastpath_direct_apps(router):
    """Verifies that direct desktop application launches route immediately to FastPath."""
    fastpath_samples = [
        "buka chrome",
        "open notepad",
        "kalkulator",
        "buka settings",
        "launch calculator",
        "buka terminal",
    ]
    for sample in fastpath_samples:
        decision = router.route(sample)
        assert decision.route == RouteType.FASTPATH, f"Expected FASTPATH for '{sample}', got {decision.route}"
        assert decision.confidence >= 0.95
        assert not decision.llm_needed
        assert decision.telemetry["latency_us"] > 0


def test_smart_router_typo_and_slang_normalization(router):
    """Verifies bounded Indonesian & English typo/slang normalization."""
    test_cases = [
        ("bukak chrome", "buka chrome", RouteType.FASTPATH),
        ("bkin folder riset", "buat folder riset", RouteType.DETERMINISTIC),
        ("cr paper ai", "cari paper ai", RouteType.DETERMINISTIC),
        ("donlot pdf", "download pdf", RouteType.DETERMINISTIC),
        ("pindahin filenya", "pindahkan file-nya", RouteType.DETERMINISTIC),
        ("buka seting", "buka settings", RouteType.FASTPATH),
    ]
    for raw_in, expected_norm, expected_route in test_cases:
        decision = router.route(raw_in)
        assert decision.normalized_input == expected_norm
        assert decision.route == expected_route, f"Expected {expected_route} for '{raw_in}', got {decision.route}"


def test_smart_router_deterministic_single_actions(router):
    """Verifies standard filesystem, diagnostic, and document commands route to Deterministic."""
    deterministic_samples = [
        "buat folder AI_Research",
        "cek python",
        "buka folder downloads",
        "buka file report.pdf",
        "baca isi data.json",
    ]
    for sample in deterministic_samples:
        decision = router.route(sample)
        assert decision.route == RouteType.DETERMINISTIC
        assert not decision.llm_needed


def test_smart_router_complex_compound_llm_routing(router):
    """Verifies multi-action chained instructions with dependencies route to LLM."""
    complex_instructions = [
        "buka chrome, lalu buka google.com, cari paper Graph RAG, download PDF-nya, lalu simpan ke folder Research",
        "buka excel, cari data kuartal 4, buat grafik perbandingan, dan simpan laporan ke Documents",
    ]
    for inst in complex_instructions:
        decision = router.route(inst)
        assert decision.route == RouteType.LLM
        assert decision.subtasks_estimate >= 2
        assert decision.llm_needed


def test_smart_router_underspecified_clarify(router):
    """Verifies vague pronouns trigger clarification."""
    vague_samples = [
        "buka itu",
        "yang tadi",
        "tolong yang itu",
        "itu aja",
    ]
    for sample in vague_samples:
        decision = router.route(sample)
        assert decision.route == RouteType.CLARIFY
        assert decision.confidence < 0.70
