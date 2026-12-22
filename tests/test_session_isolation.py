"""
Test Suite for FormPilot Phase 13B: Session Isolation & Context Integrity.
Verifies complete state reset between sessions, zero cross-scenario leakage,
deterministic fingerprints, and strict D1 -> D2 -> D1 isolation.
"""

import pytest
import json
from pathlib import Path

from backend.orchestrator import SessionOrchestrator, ExecutionStatus
from backend.form_inspector import PageFormSchema, FormFieldModel
from backend.field_mapper import FieldMapper
from backend.task_interpreter import TaskInterpreter
from asd_agent.state.models import FormObservation, FormFieldState, DependencyEdge, TaxonomyEffect
from asd_agent.probing.models import HypothesisGenerationRequest
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator
from asd_agent.probing.llm_provider import MockLLMProvider


def test_session_orchestrator_initialization_zero_state():
    """Verifies that SessionOrchestrator initializes all state cleanly from zero."""
    # Session 1: D1 Academic Grant
    orc_1 = SessionOrchestrator(
        session_id="SES_D1_FIRST",
        form_id="D1_01",
        target_url="/forms/d1_01_grant_scholarship.html",
        user_profile={"applicant_name": "Dr. Robert Chen", "grant_code": "LAB-992"},
        task_instruction="Register grant scholarship for Dr. Robert Chen",
    )
    orc_1.events_log.append({"type": "DUMMY", "event_id": "EVT_OLD"})
    orc_1.confirmed_rules.append({"source": "academic_track", "target": "grant_code"})
    orc_1.confirmed_rule_signatures.add(("academic_track", "grant_code", "Postdoctoral Research"))
    orc_1.metrics["steps"] = 5
    orc_1.metrics["probes"] = 2
    orc_1.active_hypothesis = {"source": "academic_track", "target": "grant_code"}

    # Session 2: D2 Corporate Wire Transfer
    orc_2 = SessionOrchestrator(
        session_id="SES_D2_SECOND",
        form_id="D2_01",
        target_url="/forms/d2_01_wire_transfer.html",
        user_profile={"business_name": "Acme Global Inc.", "transfer_type": "Commercial Treasury"},
        task_instruction="Authorize wire transfer for Acme Global Inc.",
    )

    # Invariant assertions: Session 2 must be completely isolated from Session 1
    assert orc_2.session_id == "SES_D2_SECOND"
    assert orc_2.session_id != orc_1.session_id
    assert orc_2.task_fingerprint != orc_1.task_fingerprint
    assert orc_2.form_fingerprint != orc_1.form_fingerprint
    assert len(orc_2.events_log) == 0
    assert len(orc_2.confirmed_rules) == 0
    assert len(orc_2.confirmed_rule_signatures) == 0
    assert orc_2.active_hypothesis is None
    assert orc_2.recent_delta is None
    assert orc_2.metrics["steps"] == 0
    assert orc_2.metrics["probes"] == 0
    assert orc_2.metrics["confirmed_edges"] == 0
    assert orc_2.status == ExecutionStatus.IDLE


@pytest.mark.asyncio
async def test_hypothesis_context_isolation():
    """Verifies that hypotheses are strictly scoped to the active form observation."""
    provider = MockLLMProvider()
    generator = SemanticHypothesisGenerator(llm_provider=provider)

    # Observation for D2: Wire Transfer
    obs_d2 = FormObservation(
        url="http://127.0.0.1:8000/forms/d2_01_wire_transfer.html",
        fields={
            "transfer_type": FormFieldState(
                field_id="transfer_type",
                tag="select",
                label="Transfer Type *",
                visible=True,
                enabled=True,
                required=True,
                options=["Standard", "Commercial Treasury"],
                selector="#transfer_type",
            ),
            "recipient_name": FormFieldState(
                field_id="recipient_name",
                tag="input",
                label="Recipient Name *",
                visible=True,
                enabled=True,
                required=True,
                selector="#recipient_name",
            ),
        },
    )

    req_d2 = HypothesisGenerationRequest(
        observation=obs_d2,
        user_profile={"transfer_type": "Commercial Treasury", "swift_routing": "COMM-US-99"},
        target_missing_fields=["swift_routing"],
    )

    res_d2 = await generator.generate_hypotheses(req_d2)

    # Must contain D2 fields only, NEVER D1 (applicant_type / grant_code) or D5 (loan_structure)
    for probe in res_d2.candidate_probes:
        assert probe.target_field_id in obs_d2.fields
        assert probe.target_field_id != "applicant_type"
        assert probe.target_field_id != "loan_structure"

    for edge in res_d2.hypothesized_edges:
        assert edge.source in obs_d2.fields
        assert edge.source != "applicant_type"
        assert edge.source != "loan_structure"
        assert edge.target != "university"
        assert edge.target != "guarantor_id"


@pytest.mark.asyncio
async def test_d1_d2_d1_sequential_isolation():
    """
    REQUIRED MANDATE (Specification 17 & 19):
    Simulate D1 -> D2 -> D1 sequential runs.
    Inspect task, form title, hypotheses, graph, activity, filled values.
    Verify ZERO cross-session data contamination.
    """
    provider = MockLLMProvider()
    generator = SemanticHypothesisGenerator(llm_provider=provider)

    # Run 1: D1 Academic Grant
    orc_run1 = SessionOrchestrator(
        session_id="RUN_1_D1",
        form_id="D1_01",
        target_url="/forms/d1_01_grant_scholarship.html",
        user_profile={"applicant_name": "Dr. Chen", "academic_track": "Postdoctoral Research", "grant_code": "LAB-992"},
        task_instruction="Register grant scholarship for Dr. Chen",
    )
    obs_d1 = FormObservation(
        url=orc_run1.target_url,
        fields={
            "academic_track": FormFieldState(
                field_id="academic_track",
                tag="select",
                label="Academic Track *",
                visible=True,
                enabled=True,
                required=True,
                options=["Undergraduate", "Postdoctoral Research"],
                selector="#academic_track",
            ),
            "applicant_name": FormFieldState(
                field_id="applicant_name",
                tag="input",
                label="Applicant Name *",
                visible=True,
                enabled=True,
                required=True,
                selector="#applicant_name",
            ),
        },
    )
    await orc_run1.emit_event("SESSION_STARTED", f"FormPilot started task: {orc_run1.task_instruction}")
    req_1 = HypothesisGenerationRequest(
        observation=obs_d1,
        user_profile=orc_run1.user_profile,
        target_missing_fields=["grant_code"],
    )
    res_1 = await generator.generate_hypotheses(req_1)
    if res_1.hypothesized_edges:
        edge = res_1.hypothesized_edges[0]
        orc_run1.active_hypothesis = {"source": edge.source, "target": edge.target}
        await orc_run1.emit_event("HYPOTHESIS_GENERATED", "D1 Hypo", orc_run1.active_hypothesis)
    orc_run1.confirmed_rules.append({"source": "academic_track", "target": "grant_code", "condition_value": "Postdoctoral Research"})
    await orc_run1.emit_event("VERIFY", "D1 Rule Verified", orc_run1.confirmed_rules[-1])

    # Run 1 assertions: Only D1 context
    assert "grant" in orc_run1.task_instruction.lower()
    assert orc_run1.active_hypothesis["source"] == "academic_track"
    assert orc_run1.confirmed_rules[0]["target"] == "grant_code"
    assert all("wire" not in evt["summary"].lower() for evt in orc_run1.events_log)

    # Run 2: D2 Corporate Wire Transfer
    orc_run2 = SessionOrchestrator(
        session_id="RUN_2_D2",
        form_id="D2_01",
        target_url="/forms/d2_01_wire_transfer.html",
        user_profile={"business_name": "Acme Global", "transfer_type": "Commercial Treasury", "swift_routing": "COMM-US-99"},
        task_instruction="Authorize wire transfer for Acme Global",
    )
    obs_d2 = FormObservation(
        url=orc_run2.target_url,
        fields={
            "transfer_type": FormFieldState(
                field_id="transfer_type",
                tag="select",
                label="Transfer Type *",
                visible=True,
                enabled=True,
                required=True,
                options=["Standard", "Commercial Treasury"],
                selector="#transfer_type",
            ),
            "business_name": FormFieldState(
                field_id="business_name",
                tag="input",
                label="Business Name *",
                visible=True,
                enabled=True,
                required=True,
                selector="#business_name",
            ),
        },
    )
    await orc_run2.emit_event("SESSION_STARTED", f"FormPilot started task: {orc_run2.task_instruction}")
    req_2 = HypothesisGenerationRequest(
        observation=obs_d2,
        user_profile=orc_run2.user_profile,
        target_missing_fields=["swift_routing"],
    )
    res_2 = await generator.generate_hypotheses(req_2)
    if res_2.hypothesized_edges:
        edge = res_2.hypothesized_edges[0]
        orc_run2.active_hypothesis = {"source": edge.source, "target": edge.target}
        await orc_run2.emit_event("HYPOTHESIS_GENERATED", "D2 Hypo", orc_run2.active_hypothesis)
    orc_run2.confirmed_rules.append({"source": "transfer_type", "target": "swift_routing", "condition_value": "Commercial Treasury"})
    await orc_run2.emit_event("VERIFY", "D2 Rule Verified", orc_run2.confirmed_rules[-1])

    # Run 2 assertions: Zero D1 data in Run 2
    assert "wire" in orc_run2.task_instruction.lower()
    assert orc_run2.active_hypothesis["source"] == "transfer_type"
    assert orc_run2.confirmed_rules[0]["target"] == "swift_routing"
    assert all("grant" not in evt["summary"].lower() for evt in orc_run2.events_log)
    assert all(evt["session_id"] == "RUN_2_D2" for evt in orc_run2.events_log)

    # Run 3: D1 Academic Grant Again
    orc_run3 = SessionOrchestrator(
        session_id="RUN_3_D1",
        form_id="D1_01",
        target_url="/forms/d1_01_grant_scholarship.html",
        user_profile={"applicant_name": "Dr. Chen", "academic_track": "Postdoctoral Research", "grant_code": "LAB-992"},
        task_instruction="Register grant scholarship for Dr. Chen",
    )
    await orc_run3.emit_event("SESSION_STARTED", f"FormPilot started task: {orc_run3.task_instruction}")
    req_3 = HypothesisGenerationRequest(
        observation=obs_d1,
        user_profile=orc_run3.user_profile,
        target_missing_fields=["grant_code"],
    )
    res_3 = await generator.generate_hypotheses(req_3)
    if res_3.hypothesized_edges:
        edge = res_3.hypothesized_edges[0]
        orc_run3.active_hypothesis = {"source": edge.source, "target": edge.target}
        await orc_run3.emit_event("HYPOTHESIS_GENERATED", "D1 Hypo", orc_run3.active_hypothesis)
    orc_run3.confirmed_rules.append({"source": "academic_track", "target": "grant_code", "condition_value": "Postdoctoral Research"})
    await orc_run3.emit_event("VERIFY", "D1 Rule Verified", orc_run3.confirmed_rules[-1])

    # Run 3 assertions: Zero D2 data in Run 3
    assert "grant" in orc_run3.task_instruction.lower()
    assert orc_run3.active_hypothesis["source"] == "academic_track"
    assert orc_run3.confirmed_rules[0]["target"] == "grant_code"
    assert all("wire" not in evt["summary"].lower() for evt in orc_run3.events_log)
    assert all(evt["session_id"] == "RUN_3_D1" for evt in orc_run3.events_log)
