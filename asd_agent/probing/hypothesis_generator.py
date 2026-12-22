"""
LLM Semantic Hypothesis Generator (Stage 5)
Synthesizes candidate probes and prior causal hypotheses based on semantic world knowledge.
Enforces strict architectural separation: evidence_level=0 for all generated hypotheses.
"""

import json
import re
from typing import Dict, List, Any, Optional

from asd_agent.state.models import FormObservation, DependencyEdge, TaxonomyEffect
from asd_agent.probing.models import (
    CandidateProbe,
    HypothesisGenerationRequest,
    HypothesisGenerationResult,
)
from asd_agent.probing.llm_provider import BaseLLMProvider


SYSTEM_PROMPT = """You are the Semantic Hypothesis Generator for ASD-Agent (Active State-Effect Discovery).
Your role is to hypothesize latent causal dependencies in dynamic web forms based on world knowledge.
You do NOT declare facts; you suggest safe candidate exploratory interactions to unlock missing profile fields.

Given:
1. Current Visible Form State (fields, types, available options).
2. User Target Profile (data the user wants to submit).
3. Missing Target Fields (profile attributes not currently visible in the DOM).
4. Verified Dependencies (dependencies already confirmed by deterministic browser diffing).

Return valid JSON with:
{
  "candidate_probes": [
    {
      "target_field_id": "<field_id to interact with>",
      "action_op": "select" | "fill" | "toggle" | "click",
      "probe_value": "<value from profile or semantic domain>",
      "intended_effect": "REVEALS" | "ENABLES" | "CHANGES_OPTIONS" | "REQUIRES",
      "target_goal_field": "<missing profile attribute this probe aims to reveal>",
      "semantic_relevance_prior": 0.0 to 1.0,
      "rationale": "<explanation of semantic coupling>",
      "is_safe": true
    }
  ],
  "hypothesized_dependencies": [
    {
      "source": "<source field_id>",
      "condition_operator": "EQUALS",
      "condition_value": "<value>",
      "action_op": "select" | "fill" | "toggle" | "click",
      "effect": "REVEALS" | "ENABLES" | "CHANGES_OPTIONS" | "REQUIRES",
      "target": "<target field_id or expected field name>",
      "prior_confidence": 0.1 to 0.95
    }
  ]
}

CRITICAL RULES:
- Only propose safe, reversible exploratory actions (e.g. dropdown selection, radio toggle).
- Never propose clicking 'Submit', 'Pay', or irreversible buttons as probes.
- Provide ONLY the JSON object. No conversational markdown around it.
"""


class SemanticHypothesisGenerator:
    """Generates unverified candidate causal hypotheses from semantic priors."""

    def __init__(self, llm_provider: BaseLLMProvider):
        self.llm_provider = llm_provider

    def _build_prompt(self, request: HypothesisGenerationRequest) -> str:
        visible_summary = []
        for fid, f in request.observation.fields.items():
            if f.visible:
                opt_str = f", Options: {f.options}" if f.options else ""
                visible_summary.append(
                    f"- ID: {fid} | Tag: {f.tag} | Label: '{f.label}' | Value: '{f.value}'{opt_str}"
                )

        verified_str = []
        for edge in request.existing_verified_edges:
            verified_str.append(
                f"- {edge.source} == '{edge.condition_value}' -> {edge.effect.value} -> {edge.target}"
            )

        prompt = (
            f"{SYSTEM_PROMPT}\n\n"
            f"=== CURRENT VISIBLE FORM FIELDS ===\n"
            f"{chr(10).join(visible_summary) if visible_summary else 'No fields visible'}\n\n"
            f"=== USER PROFILE GOALS ===\n"
            f"{json.dumps(request.user_profile, indent=2)}\n\n"
            f"=== TARGET MISSING PROFILE FIELDS ===\n"
            f"{json.dumps(request.target_missing_fields)}\n\n"
            f"=== ALREADY VERIFIED DEPENDENCIES (DO NOT DUPLICATE) ===\n"
            f"{chr(10).join(verified_str) if verified_str else 'None yet verified'}\n\n"
            f"Generate candidate probes and semantic hypotheses now:"
        )
        return prompt

    def _clean_json_response(self, text: str) -> Dict[str, Any]:
        text = text.strip()
        # Strip markdown code blocks if present
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\n", "", text)
            text = re.sub(r"\n```$", "", text)
        return json.loads(text.strip())

    async def generate_hypotheses(
        self, request: HypothesisGenerationRequest
    ) -> HypothesisGenerationResult:
        prompt = self._build_prompt(request)
        raw_response = await self.llm_provider.generate_text(prompt, temperature=0.0)

        try:
            parsed = self._clean_json_response(raw_response)
        except json.JSONDecodeError:
            # Fallback to empty result if parsing fails
            return HypothesisGenerationResult(raw_llm_response=raw_response)

        probes: List[CandidateProbe] = []
        for p in parsed.get("candidate_probes", []):
            try:
                probes.append(
                    CandidateProbe(
                        target_field_id=p["target_field_id"],
                        action_op=p.get("action_op", "select"),
                        probe_value=str(p.get("probe_value", "")),
                        intended_effect=TaxonomyEffect(p.get("intended_effect", "REVEALS")),
                        target_goal_field=p.get("target_goal_field", ""),
                        semantic_relevance_prior=float(p.get("semantic_relevance_prior", 0.5)),
                        rationale=p.get("rationale", ""),
                        is_safe=bool(p.get("is_safe", True)),
                    )
                )
            except (KeyError, ValueError):
                continue

        hypothesized_edges: List[DependencyEdge] = []
        for h in parsed.get("hypothesized_dependencies", []):
            try:
                # STRICT SEPARATION GUARANTEE:
                # Hypothesized edges ALWAYS carry evidence_level = 0
                hypothesized_edges.append(
                    DependencyEdge(
                        source=h["source"],
                        condition_operator=h.get("condition_operator", "EQUALS"),
                        condition_value=str(h.get("condition_value", "")),
                        action_op=h.get("action_op", "select"),
                        effect=TaxonomyEffect(h.get("effect", "REVEALS")),
                        target=h["target"],
                        evidence_level=0,  # Explicitly ZERO empirical evidence
                        confidence=float(h.get("prior_confidence", 0.5)),
                        is_reversible=True,
                    )
                )
            except (KeyError, ValueError):
                continue

        # Strict context integrity validation:
        # Discard candidate probes and hypothesized edges targeting fields not in the active form
        if request.observation and request.observation.fields:
            valid_field_ids = set(request.observation.fields.keys())
            probes = [p for p in probes if p.target_field_id in valid_field_ids]
            hypothesized_edges = [h for h in hypothesized_edges if h.source in valid_field_ids]

        result = HypothesisGenerationResult(
            candidate_probes=probes,
            hypothesized_edges=hypothesized_edges,
            raw_llm_response=raw_response,
        )

        # Architectural invariant check
        assert result.validate_strict_separation(), (
            "Invariant violation: Hypothesized edge generated with non-zero empirical evidence level!"
        )

        return result
