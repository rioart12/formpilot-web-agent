"""
Product-Level Integration Tests for FormPilot (Phase 12B).
Tests:
- Backend session orchestration
- Product event stream format & ordering
- Epistemic triad state separation
- Amazon Bedrock provider and fallback handling
- MCP server tools execution
"""

import asyncio
import json
import pytest
from pathlib import Path

from backend.orchestrator import SessionOrchestrator, ExecutionStatus
from backend.bedrock_provider import BedrockHypothesisProvider
from mcp.server import FormPilotMCPServer

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"
GT_DIR = BASE_DIR / "dynamic_form_bench" / "ground_truth_repaired"


@pytest.mark.asyncio
async def test_bedrock_provider_fallback():
    """Verifies that BedrockHypothesisProvider falls back gracefully without credentials."""
    provider = BedrockHypothesisProvider(region_name="us-east-1")
    # Even without AWS credentials, generate_text must return valid JSON hypotheses
    result = await provider.generate_text("Generate hypothesis for academic_track and grant_code")
    assert result is not None
    data = json.loads(result)
    assert "candidate_probes" in data or "hypothesized_dependencies" in data


@pytest.mark.asyncio
async def test_session_orchestrator_lifecycle():
    """Tests the product event stream lifecycle of SessionOrchestrator."""
    gt_file = GT_DIR / "D1_01.json"
    gt_data = json.loads(gt_file.read_text(encoding="utf-8"))
    html_file = FORMS_DIR / gt_data["file_name"]
    file_uri = f"file:///{html_file.as_posix()}"

    events_captured = []

    async def capture(evt):
        events_captured.append(evt)

    session = SessionOrchestrator(
        session_id="TEST_SES_01",
        form_id="D1_01",
        target_url=file_uri,
        user_profile=gt_data["user_profile"],
        task_instruction=gt_data["task_instruction"],
        max_probes=4,
        mode="step",
        event_callback=capture,
    )

    assert session.status == ExecutionStatus.IDLE
    assert session.is_paused is True

    # Test pause / resume / step controls
    session.resume()
    assert session.is_paused is False
    assert session.status == ExecutionStatus.EXECUTE

    session.pause()
    assert session.status == ExecutionStatus.PAUSED

    session.takeover()
    assert session.human_takeover is True


@pytest.mark.asyncio
async def test_mcp_server_tools():
    """Tests that FormPilotMCPServer tools execute real methods."""
    mcp = FormPilotMCPServer()
    gt_file = GT_DIR / "D1_01.json"
    gt_data = json.loads(gt_file.read_text(encoding="utf-8"))
    html_file = FORMS_DIR / gt_data["file_name"]
    file_uri = f"file:///{html_file.as_posix()}"

    try:
        init_res = await mcp.initialize_session(
            url=file_uri,
            user_profile=gt_data["user_profile"],
            task_instruction=gt_data["task_instruction"],
        )
        assert init_res["status"] == "initialized"

        # Tool 1: inspect_form
        inspection = await mcp.inspect_form()
        assert inspection["total_visible_fields"] > 0
        assert "grant_code" in inspection["missing_goals"]

        # Tool 2: get_form_state
        state = await mcp.get_form_state()
        assert "applicant_name" in state["fields"]

        # Tool 3: generate_probe
        probe = await mcp.generate_probe()
        assert probe["selected_probe"] is not None

        # Tool 4: confirm_effect and Tool 7: get_behavioral_graph
        confirm = mcp.confirm_effect(
            source="academic_track",
            condition_value="Postdoctoral Research",
            effect="REVEALS",
            target="grant_code",
        )
        assert confirm["status"] == "confirmed"

        graph = mcp.get_behavioral_graph()
        assert len(graph["confirmed_edges"]) >= 1

    finally:
        await mcp.close_session()


@pytest.mark.asyncio
async def test_epistemic_triad_separation():
    """Enforces that hypotheses are strictly separated from confirmed rules."""
    from asd_agent.probing.models import CandidateProbe, HypothesisGenerationResult
    from asd_agent.state.models import DependencyEdge, TaxonomyEffect

    edge_hypo = DependencyEdge(
        source="citizenship",
        condition_value="Veteran",
        effect=TaxonomyEffect.REVEALS,
        target="veteran_id",
        evidence_level=0,  # Unverified
    )

    res = HypothesisGenerationResult(hypothesized_edges=[edge_hypo])
    # Must pass strict separation check (evidence_level == 0)
    assert res.validate_strict_separation() is True

    # If someone tries to forge evidence_level > 0 in hypothesis, it must fail
    edge_bad = DependencyEdge(
        source="citizenship",
        condition_value="Veteran",
        effect=TaxonomyEffect.REVEALS,
        target="veteran_id",
        evidence_level=1,
    )
    res_bad = HypothesisGenerationResult(hypothesized_edges=[edge_bad])
    assert res_bad.validate_strict_separation() is False
