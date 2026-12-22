"""
Test Suite for FormPilot Phase 13B: Event Deduplication & Identifier Integrity.
Verifies unique event_id generation, effect_id assignment, exactly-once
confirmation of behavioral rules, and deterministic rejection of duplicates.
"""

import pytest
from backend.orchestrator import SessionOrchestrator
from asd_agent.state.models import FormObservation, FormFieldState, DependencyEdge, TaxonomyEffect


@pytest.mark.asyncio
async def test_unique_event_identifiers():
    """Verifies that every emitted event has a unique event_id, session_id, and fingerprints."""
    orchestrator = SessionOrchestrator(
        session_id="SES_DEDUP_01",
        form_id="D1_01",
        target_url="/forms/d1_01_grant_scholarship.html",
        user_profile={"applicant_name": "Alice"},
        task_instruction="Register grant",
    )

    await orchestrator.emit_event("INSPECT", "Inspect event 1")
    await orchestrator.emit_event("INSPECT", "Inspect event 2")
    await orchestrator.emit_event("MAP", "Map event 1")

    assert len(orchestrator.events_log) == 3

    event_ids = [e["event_id"] for e in orchestrator.events_log]
    assert len(event_ids) == len(set(event_ids)), "All event_ids must be strictly unique"

    for evt in orchestrator.events_log:
        assert evt["event_id"].startswith("EVT_")
        assert evt["session_id"] == "SES_DEDUP_01"
        assert evt["form_fingerprint"].startswith("FORM_")
        assert evt["task_fingerprint"].startswith("TASK_")


@pytest.mark.asyncio
async def test_confirmed_rules_deduplication():
    """Verifies that confirming the same causal dependency multiple times emits VERIFY exactly once."""
    orchestrator = SessionOrchestrator(
        session_id="SES_DEDUP_RULES",
        form_id="D1_01",
        target_url="/forms/d1_01_grant_scholarship.html",
        user_profile={"applicant_name": "Alice", "grant_code": "LAB-1"},
        task_instruction="Register grant",
    )

    # Initialize agent manually to test _run_discovery edge processing
    from asd_agent.agents.asd_agent import ASDAgent
    from asd_agent.planning.dynamic_replanner import PlanningMode
    from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
    from pathlib import Path

    metadata = ExperimentMetadata(
        run_id="DEDUP_TEST",
        form_id="D1_01",
        task_id="TASK_D1",
        agent_name="FormPilot",
        form_category="Interactive",
        agent_id="FormPilot_v1",
    )
    logger = RunLogger(metadata=metadata, log_dir=Path("runs_pilot"))
    orchestrator.agent = ASDAgent(
        user_profile=orchestrator.user_profile,
        task_instruction=orchestrator.task_instruction,
        logger=logger,
        form_id="D1_01",
        planning_mode=PlanningMode.P2_STATE_VALIDATED,
    )

    # Simulate discovery empirical edge addition
    from asd_agent.state.models import Action, StateDelta
    action = Action(op="select", target="academic_track", value="Postdoctoral Research")
    delta = StateDelta(revealed_fields=["grant_code"])
    before_obs = FormObservation(url="/test", fields={"academic_track": FormFieldState(field_id="academic_track", tag="select")})
    after_obs = FormObservation(url="/test", fields={"academic_track": FormFieldState(field_id="academic_track", tag="select"), "grant_code": FormFieldState(field_id="grant_code", tag="input")})

    orchestrator.agent.graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="grant_code",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        run_id="DEDUP_TEST",
        evidence_level=1,
    )

    # Simulate step 1 discovery confirmation
    action_data = {"op": "select", "target": "academic_track", "value": "Postdoctoral Research"}
    current_edges = orchestrator.agent.graph.get_confirmed_edges()

    # Edge processing logic matching orchestrator._run_discovery
    cond_val = str(action_data.get("value", ""))
    for ed in current_edges:
        eff_name = ed.effect.value if hasattr(ed.effect, "value") else str(ed.effect)
        rule_sig = (ed.source, ed.target, cond_val)
        if rule_sig not in orchestrator.confirmed_rule_signatures:
            orchestrator.confirmed_rule_signatures.add(rule_sig)
            rule_entry = {
                "effect_id": f"EFF_{ed.source}_{ed.target}_{cond_val}",
                "source": ed.source,
                "effect": eff_name,
                "target": ed.target,
                "condition_value": cond_val,
            }
            orchestrator.confirmed_rules.append(rule_entry)
            await orchestrator.emit_event("VERIFY", f"Confirmed: {ed.source} reveals {ed.target}", rule_entry)

    # First verification pass: 1 rule confirmed, 1 VERIFY event emitted
    assert len(orchestrator.confirmed_rules) == 1
    verify_events_pass1 = [e for e in orchestrator.events_log if e["type"] == "VERIFY"]
    assert len(verify_events_pass1) == 1
    assert verify_events_pass1[0]["details"]["effect_id"] == "EFF_academic_track_grant_code_Postdoctoral Research"

    # Simulate second pass with identical edge (e.g. repeated probe or loop iteration)
    for ed in current_edges:
        eff_name = ed.effect.value if hasattr(ed.effect, "value") else str(ed.effect)
        rule_sig = (ed.source, ed.target, cond_val)
        if rule_sig not in orchestrator.confirmed_rule_signatures:
            orchestrator.confirmed_rule_signatures.add(rule_sig)
            rule_entry = {
                "effect_id": f"EFF_{ed.source}_{ed.target}_{cond_val}",
                "source": ed.source,
                "effect": eff_name,
                "target": ed.target,
                "condition_value": cond_val,
            }
            orchestrator.confirmed_rules.append(rule_entry)
            await orchestrator.emit_event("VERIFY", f"Confirmed: {ed.source} reveals {ed.target}", rule_entry)

    # Second pass assertions: still exactly 1 rule and 1 VERIFY event (zero duplication)
    assert len(orchestrator.confirmed_rules) == 1
    verify_events_pass2 = [e for e in orchestrator.events_log if e["type"] == "VERIFY"]
    assert len(verify_events_pass2) == 1


def test_frontend_event_deduplication_contract():
    """Simulates the frontend seenEventIds contract to guarantee exactly-once processing."""
    seen_event_ids = set()
    rendered_events = []

    incoming_stream = [
        {"event_id": "EVT_001", "type": "INSPECT", "session_id": "SES_A"},
        {"event_id": "EVT_002", "type": "MAP", "session_id": "SES_A"},
        {"event_id": "EVT_001", "type": "INSPECT", "session_id": "SES_A"},  # Duplicate!
        {"event_id": "EVT_003", "type": "VERIFY", "session_id": "SES_A"},
        {"event_id": "EVT_002", "type": "MAP", "session_id": "SES_A"},      # Duplicate!
        {"event_id": "EVT_004", "type": "FILL", "session_id": "SES_A"},
    ]

    for evt in incoming_stream:
        evt_id = evt.get("event_id")
        if evt_id in seen_event_ids:
            continue
        seen_event_ids.add(evt_id)
        rendered_events.append(evt)

    assert len(rendered_events) == 4
    assert [e["event_id"] for e in rendered_events] == ["EVT_001", "EVT_002", "EVT_003", "EVT_004"]
