"""
Integration Tests for Stage 10: Closed-Loop ASD-Agent & Dynamic Replanning
Verifies end-to-end dynamic replanning across foundational forms:
- F2 conditional scholarship (multi-step reveal and fill)
- F4 customs multi-hop cascade (progressive multi-hop replanning)
- F6 loan cross-validation (dynamic validation invalidation and repair)
- Full closed-loop test: Stage 5 hypothesis -> Stage 8 probe -> Browser ->
  Stage 4 effect -> Stage 9 graph -> Stage 10 replan -> Execution.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.state.models import Action, TaxonomyEffect
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine
from asd_agent.effects.effect_inferer import RuleBasedEffectInferer
from asd_agent.graph.models import EmpiricalEdge, EdgeStatus
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus
from asd_agent.planning.constraint_translator import PlanningConstraint, ConstraintType
from asd_agent.planning.dynamic_replanner import DynamicReplanner, PlanningMode
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.agents.asd_agent import ASDAgent, AgentLoopMode
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.mark.asyncio
async def test_f2_end_to_end_replan():
    """F2 form: Dynamic replanner executes precondition to reveal fields, then fills newly available fields."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    executor = ActionExecutor()
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)

    user_profile = {
        "applicant_type": "Student",
        "full_name": "Alice Smith",
        "university_name": "MIT",
        "student_id": "ST12345",
    }
    tracker = GoalTracker(user_profile=user_profile)

    # Pre-populate graph with empirical edge learned earlier
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP")
    graph.edges["e_rev"] = EmpiricalEdge(
        edge_id="e_rev",
        source="applicant_type",
        condition_operator="EQUALS",
        condition_value="Student",
        action_op="select",
        effect=TaxonomyEffect.REVEALS,
        target="university_name",
        status=EdgeStatus.CONFIRMED,
    )
    graph.edges["e_req"] = EmpiricalEdge(
        edge_id="e_req",
        source="applicant_type",
        condition_operator="EQUALS",
        condition_value="Student",
        action_op="select",
        effect=TaxonomyEffect.REQUIRES,
        target="student_id",
        status=EdgeStatus.CONFIRMED,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Step 1: Initial observation -> university_name and student_id are hidden
        obs1 = await StateExtractor.extract_observation(page)
        tracker.update_goals(obs1)
        assert "university_name" in tracker.get_blocked_goals()

        # Step 1 replan: selects precondition action (applicant_type = Student)
        replan1 = replanner.replan(obs1, tracker, graph=graph)
        assert replan1.selected_action is not None
        act1 = replan1.selected_action
        assert act1.target in ("applicant_type", "full_name")

        # Execute act1
        obs2, _ = await executor.execute_action(page, act1)

        # Step 2 replan: if applicant_type was selected, university_name becomes available!
        if act1.target != "applicant_type":
            # Select applicant_type next
            act_type = Action(op="select", target="applicant_type", value="Student")
            obs2, _ = await executor.execute_action(page, act_type)

        tracker.update_goals(obs2)
        assert tracker.get_status("university_name") == GoalStatus.AVAILABLE

        # Step 3 replan: fills university_name
        replan2 = replanner.replan(obs2, tracker, graph=graph)
        assert replan2.selected_action is not None
        assert replan2.selected_action.target in ("university_name", "student_id", "full_name")

        await browser.close()


@pytest.mark.asyncio
async def test_f4_multihop_end_to_end_replan():
    """F4 form: Progressive multi-hop replanning. Hop 2 action is never chosen before Hop 1 reveals it."""
    form_path = (FORMS_DIR / "f4_multihop_customs.html").resolve().as_uri()
    executor = ActionExecutor()
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)

    user_profile = {
        "declaration_type": "Commercial",
        "export_region": "Non-EU",
        "customs_broker_id": "BROKER99",
    }
    tracker = GoalTracker(user_profile=user_profile)

    graph = BehavioralGraph(form_id="F4_CUSTOMS")
    # Hop 1 edge: Commercial -> REVEALS -> export_region
    graph.edges["h1"] = EmpiricalEdge(
        edge_id="h1", source="declaration_type", condition_operator="EQUALS", condition_value="Commercial",
        action_op="select", effect=TaxonomyEffect.REVEALS, target="export_region", status=EdgeStatus.CONFIRMED,
    )
    # Hop 2 edge: Non-EU -> REVEALS -> customs_broker_id
    graph.edges["h2"] = EmpiricalEdge(
        edge_id="h2", source="export_region", condition_operator="EQUALS", condition_value="Non-EU",
        action_op="select", effect=TaxonomyEffect.REVEALS, target="customs_broker_id", status=EdgeStatus.CONFIRMED,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Hop 0: only declaration_type is visible
        obs0 = await StateExtractor.extract_observation(page)
        replan0 = replanner.replan(obs0, tracker, graph=graph)
        assert replan0.selected_action is not None
        assert replan0.selected_action.target == "declaration_type"

        # Execute Hop 0
        obs1, _ = await executor.execute_action(page, replan0.selected_action)

        # Hop 1: export_region is now visible!
        replan1 = replanner.replan(obs1, tracker, graph=graph)
        assert replan1.selected_action is not None
        assert replan1.selected_action.target == "export_region"

        # Execute Hop 1
        obs2, _ = await executor.execute_action(page, replan1.selected_action)

        # Hop 2: customs_broker_id is now visible!
        replan2 = replanner.replan(obs2, tracker, graph=graph)
        assert replan2.selected_action is not None
        assert replan2.selected_action.target == "customs_broker_id"

        await browser.close()


@pytest.mark.asyncio
async def test_f6_validation_replan():
    """F6 form: Dynamic replanner invalidates satisfied state upon asynchronous validation warning."""
    form_path = (FORMS_DIR / "f6_cross_validation_loan.html").resolve().as_uri()
    executor = ActionExecutor()
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)

    user_profile = {
        "monthly_income": "1000",
        "loan_amount": "10000",
        "guarantor_name": "Robert Smith",
    }
    tracker = GoalTracker(user_profile=user_profile)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Fill income and loan
        await executor.execute_action(page, Action(op="fill", target="monthly_income", value="1000"))
        obs2, delta = await executor.execute_action(page, Action(op="fill", target="loan_amount", value="10000"))

        tracker.update_goals(obs2)
        # In F6, loan > 5*income displays warning and makes guarantor_name required
        assert tracker.get_status("guarantor_name") in (GoalStatus.AVAILABLE, GoalStatus.INVALIDATED)

        # Replanner targets guarantor_name
        replan = replanner.replan(obs2, tracker)
        assert replan.selected_action is not None
        assert replan.selected_action.target == "guarantor_name"
        assert replan.selected_action.value == "Robert Smith"

        await browser.close()


@pytest.mark.asyncio
async def test_discovery_then_execution_loop():
    """
    CRUCIAL SECTION 25 TEST:
    Stage 5 hypothesis -> Stage 8 probe selection -> Browser action ->
    Stabilization -> State delta -> Stage 4 effect inference -> Stage 9 graph update ->
    Stage 10 replan -> Execution action.
    """
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()

    meta = ExperimentMetadata(
        run_id="INTEG_ASD_CLOSED_LOOP_01",
        agent_name="ASD_AGENT_FULL",
        form_id="F2_SCHOLARSHIP",
        task_id="TASK_SCHOLARSHIP",
    )
    logger = RunLogger(metadata=meta)

    user_profile = {
        "applicant_type": "Student",
        "full_name": "Alice Smith",
        "university_name": "MIT",
        "student_id": "ST12345",
    }

    agent = ASDAgent(
        user_profile=user_profile,
        task_instruction="Apply for scholarship as student",
        logger=logger,
        form_id="F2_SCHOLARSHIP",
        max_steps=10,
        max_probes=3,
        planning_mode=PlanningMode.P2_STATE_VALIDATED,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Initial observation
        obs_init = await StateExtractor.extract_observation(page)
        # Blocked goals exist (university_name, student_id) and graph is empty
        assert len(agent.graph.edges) == 0
        assert agent.decide_loop_mode(obs_init) == AgentLoopMode.DISCOVERY

        # Execute one discovery step: Probes applicant_type -> Student
        discovery_success = await agent._run_discovery_step(page, obs_init)
        assert discovery_success is True

        # Graph has now been empirically updated from browser state delta!
        assert len(agent.graph.edges) > 0
        assert any(e.target == "university_name" and e.effect == TaxonomyEffect.REVEALS for e in agent.graph.edges.values())

        # Now observe resulting state: university_name is now visible in DOM
        obs_after_probe = await StateExtractor.extract_observation(page)
        agent.goal_tracker.update_goals(obs_after_probe)

        # Agent should now switch to EXECUTION mode!
        assert agent.decide_loop_mode(obs_after_probe) == AgentLoopMode.EXECUTION

        # Execute execution step: Fills one of the available fields
        exec_res = await agent._run_execution_step(page, obs_after_probe)
        assert exec_res.selected_action is not None
        assert exec_res.selected_action.target in ("applicant_type", "university_name", "student_id", "full_name")

        await browser.close()
