"""
Unit Tests for Stage 5: LLM Semantic Hypothesis Generator
Verifies schema compliance, prompt construction, and strict separation between hypotheses and evidence.
"""

import pytest
from asd_agent.state.models import (
    FormObservation,
    FormFieldState,
    DependencyEdge,
    TaxonomyEffect,
)
from asd_agent.probing.models import (
    CandidateProbe,
    HypothesisGenerationRequest,
    HypothesisGenerationResult,
)
from asd_agent.probing.llm_provider import MockLLMProvider
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator


@pytest.fixture
def sample_observation() -> FormObservation:
    """Creates a mock initial FormObservation matching F2 scholarship form."""
    return FormObservation(
        url="http://127.0.0.1:8000/forms/f2_conditional",
        fields={
            "applicant_type": FormFieldState(
                field_id="applicant_type",
                tag="select",
                label="Applicant Type *",
                visible=True,
                enabled=True,
                required=True,
                options=["", "Student", "Professional", "Other"],
                selector="#applicant_type",
            ),
            "full_name": FormFieldState(
                field_id="full_name",
                tag="input",
                label="Full Name *",
                visible=True,
                enabled=True,
                required=True,
                selector="#full_name",
            ),
            "university_name": FormFieldState(
                field_id="university_name",
                tag="input",
                label="University / Institution Name *",
                visible=False,  # Latent!
                enabled=True,
                required=False,
                selector="#university_name",
            ),
        },
    )


@pytest.mark.asyncio
async def test_hypothesis_generation_strict_separation(sample_observation):
    """Verifies that all generated hypotheses carry evidence_level = 0 and pass separation validation."""
    canned_llm_output = {
        "candidate_probes": [
            {
                "target_field_id": "applicant_type",
                "action_op": "select",
                "probe_value": "Student",
                "intended_effect": "REVEALS",
                "target_goal_field": "university_name",
                "semantic_relevance_prior": 0.92,
                "rationale": "Applicant profile specifies Student; selecting Student reveals university.",
                "is_safe": True,
            }
        ],
        "hypothesized_dependencies": [
            {
                "source": "applicant_type",
                "condition_operator": "EQUALS",
                "condition_value": "Student",
                "action_op": "select",
                "effect": "REVEALS",
                "target": "university_name",
                "prior_confidence": 0.88,
            }
        ],
    }

    mock_provider = MockLLMProvider(canned_response_json=canned_llm_output)
    generator = SemanticHypothesisGenerator(mock_provider)

    request = HypothesisGenerationRequest(
        observation=sample_observation,
        user_profile={
            "applicant_type": "Student",
            "full_name": "Alice Chen",
            "university_name": "MIT",
        },
        target_missing_fields=["university_name"],
    )

    result = await generator.generate_hypotheses(request)

    # 1. Verify candidate probe properties
    assert len(result.candidate_probes) == 1
    probe = result.candidate_probes[0]
    assert probe.target_field_id == "applicant_type"
    assert probe.probe_value == "Student"
    assert probe.intended_effect == TaxonomyEffect.REVEALS
    assert probe.semantic_relevance_prior == 0.92
    assert probe.is_safe is True

    # 2. Verify strict separation invariant on hypothesized edge
    assert len(result.hypothesized_edges) == 1
    edge = result.hypothesized_edges[0]
    assert edge.source == "applicant_type"
    assert edge.target == "university_name"
    assert edge.effect == TaxonomyEffect.REVEALS
    assert edge.confidence == 0.88
    # CRITICAL SEPARATION CHECK:
    assert edge.evidence_level == 0, "Hypothesis must carry evidence_level = 0"
    assert result.validate_strict_separation() is True


@pytest.mark.asyncio
async def test_separation_validation_fails_on_corrupted_evidence():
    """Verifies that validate_strict_separation detects any edge contaminated with empirical evidence."""
    corrupted_result = HypothesisGenerationResult(
        candidate_probes=[],
        hypothesized_edges=[
            DependencyEdge(
                source="applicant_type",
                condition_value="Student",
                effect=TaxonomyEffect.REVEALS,
                target="university_name",
                evidence_level=1,  # ILLEGAL: Hypothesis claiming empirical evidence!
                confidence=0.9,
            )
        ],
    )
    assert corrupted_result.validate_strict_separation() is False


@pytest.mark.asyncio
async def test_prompt_includes_existing_verified_edges(sample_observation):
    """Verifies that verified edges are included in prompt so the LLM avoids redundant hypotheses."""
    mock_provider = MockLLMProvider()
    generator = SemanticHypothesisGenerator(mock_provider)

    verified_edge = DependencyEdge(
        source="declaration_type",
        condition_value="Commercial",
        effect=TaxonomyEffect.REVEALS,
        target="export_region",
        evidence_level=1,
        confidence=1.0,
    )

    request = HypothesisGenerationRequest(
        observation=sample_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        existing_verified_edges=[verified_edge],
    )

    await generator.generate_hypotheses(request)

    last_prompt = mock_provider.call_history[-1]
    assert "ALREADY VERIFIED DEPENDENCIES" in last_prompt
    assert "declaration_type == 'Commercial' -> REVEALS -> export_region" in last_prompt
    assert "TARGET MISSING PROFILE FIELDS" in last_prompt
    assert "university_name" in last_prompt


@pytest.mark.asyncio
async def test_markdown_codeblock_cleaning(sample_observation):
    """Verifies that JSON wrapped in markdown code blocks is cleanly parsed."""
    class MarkdownWrappingProvider(MockLLMProvider):
        async def generate_text(self, prompt: str, temperature: float = 0.0) -> str:
            return "```json\n" + await super().generate_text(prompt) + "\n```"

    generator = SemanticHypothesisGenerator(MarkdownWrappingProvider())
    request = HypothesisGenerationRequest(
        observation=sample_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
    )

    result = await generator.generate_hypotheses(request)
    assert len(result.candidate_probes) == 1
    assert result.candidate_probes[0].target_field_id == "applicant_type"


@pytest.mark.asyncio
async def test_resilience_to_malformed_llm_output(sample_observation):
    """Verifies that malformed non-JSON LLM responses do not crash the system."""
    class BrokenProvider(MockLLMProvider):
        async def generate_text(self, prompt: str, temperature: float = 0.0) -> str:
            return "Sorry, as an AI language model I cannot predict web forms."

    generator = SemanticHypothesisGenerator(BrokenProvider())
    request = HypothesisGenerationRequest(
        observation=sample_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
    )

    result = await generator.generate_hypotheses(request)
    assert len(result.candidate_probes) == 0
    assert len(result.hypothesized_edges) == 0
    assert "Sorry, as an AI language model" in result.raw_llm_response
