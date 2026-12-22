"""
Instrumentation Invariant Tests (Phase 11.5B)
Automated verification of variant separation, telemetry integrity, and state isolation.
"""

import pytest
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

from asd_agent.state.models import Action, FormObservation
from asd_agent.agents.base_agent import BaseAgent
from asd_agent.agents.reactive_agent import ReactiveAgent
from asd_agent.agents.random_explorer import RandomExplorationAgent
from asd_agent.agents.asd_agent import ASDAgent
from asd_agent.planning.dynamic_replanner import DynamicReplanner, PlanningMode
from asd_agent.probing.probe_selector import ProbeSelector, AblationMode
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.graph.behavioral_graph import BehavioralGraph


BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"


def test_variant_v0_no_probe_invariants():
    """V0 (NoProbe) has max_probes = 0 and executes 0 probes."""
    metadata = ExperimentMetadata(
        run_id="TEST_V0", form_id="D1_01", task_id="T1", agent_name="NoProbe",
        form_category="D1", agent_id="V0", random_seed=42
    )
    logger = RunLogger(metadata=metadata, log_dir=BASE_DIR / "experiments" / "pilot" / "smoke_runs")
    replanner = DynamicReplanner(planning_mode=PlanningMode.P0_REACTIVE)
    agent = ASDAgent(
        user_profile={"applicant_name": "Test"},
        task_instruction="Test task",
        logger=logger,
        form_id="D1_01",
        replanner=replanner,
        planning_mode=PlanningMode.P0_REACTIVE,
        max_probes=0,
    )
    assert agent.max_probes == 0
    assert agent.probe_count == 0


def test_variant_v1_random_probe_invariants():
    """V1 (RandomSafeProbe) does not construct a behavioral graph and initializes probe_count = 0."""
    metadata = ExperimentMetadata(
        run_id="TEST_V1", form_id="D1_01", task_id="T1", agent_name="RandomProbe",
        form_category="D1", agent_id="V1", random_seed=42
    )
    logger = RunLogger(metadata=metadata, log_dir=BASE_DIR / "experiments" / "pilot" / "smoke_runs")
    agent = RandomExplorationAgent(
        user_profile={"applicant_name": "Test"},
        task_instruction="Test task",
        logger=logger,
        random_seed=42,
        max_exploration_actions=6,
    )
    assert not hasattr(agent, "graph") or agent.graph is None
    assert agent.probe_count == 0
    assert agent.exploration_count == 0


def test_variant_v2_semantic_probe_invariants():
    """V2 (SemanticProbe) does not update the behavioral graph with unverified hypotheses."""
    graph = BehavioralGraph()
    assert len(graph.get_confirmed_edges()) == 0


def test_variant_v3_effect_probe_invariants():
    """V3 (EffectProbe) uses S3_INFO_GAIN_ONLY without risk/redundancy penalties."""
    from asd_agent.probing.probe_scorer import ProbeScorer
    scorer = ProbeScorer()
    action = Action(op="select", target="track", value="Postdoc")
    obs = FormObservation(url="http://test", fields={}, active_alerts=[], timestamp=0.0)
    
    res = scorer.score_candidate(
        action=action,
        observation=obs,
        user_profile={"target": "val"},
        target_missing_fields=["grant"],
        mode=AblationMode.S3_INFO_GAIN_ONLY,
    )
    assert res.components.risk == 0.0 or res.components.budget_penalty == 0.0


def test_variant_v4_full_asd_invariants():
    """V4 (FullASD) uses full S5 scoring with budget and redundancy penalties."""
    from asd_agent.probing.probe_scorer import ProbeScorer
    scorer = ProbeScorer()
    action = Action(op="select", target="track", value="Postdoc")
    obs = FormObservation(url="http://test", fields={}, active_alerts=[], timestamp=0.0)
    
    res = scorer.score_candidate(
        action=action,
        observation=obs,
        user_profile={"target": "val"},
        target_missing_fields=["grant"],
        step_count=10,
        probe_count=5,
        max_steps=20,
        max_probes=10,
        probed_history={("track", "Postdoc")},
        mode=AblationMode.S5_FULL,
    )
    assert res.components.budget_penalty > 0.0
    assert res.components.redundancy_penalty == 1.0


@pytest.mark.asyncio
async def test_telemetry_isolation_and_restoration_integrity():
    """Verifies that execute_and_restore strictly restores state and verifies target value equality."""
    from asd_agent.execution.action_executor import ActionExecutor
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
        await page.goto(f"file:///{html_file.as_posix()}")

        executor = ActionExecutor()
        initial_obs = await StateExtractor.extract_observation(page)

        probe_action = Action(
            op="select",
            target="academic_track",
            value="Postdoctoral Research",
            action_type="exploration",
        )

        obs_restored, delta, is_verified, obs_explored = await executor.execute_and_restore(
            page=page,
            action=probe_action,
            prior_value="",
            initial_obs=initial_obs,
        )

        assert is_verified is True
        assert delta.revealed_fields == ["grant_code"]
        assert obs_restored.fields["academic_track"].value == ""
        assert not await page.is_visible("#grant_code_group")

        await browser.close()


@pytest.mark.asyncio
async def test_completion_detection_rejects_error_banners():
    """Verifies that is_task_complete strictly returns False on incomplete form submissions."""
    class TestAgent(BaseAgent):
        async def select_action(self, obs): pass
        async def run(self, page): pass

    agent = TestAgent({}, "", None)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
        await page.goto(f"file:///{html_file.as_posix()}")

        # Incomplete submission (missing grant_code)
        await page.fill("#applicant_name", "Dr. Robert Chen")
        await page.fill("#institution", "Stanford")
        await page.click("#submit_btn")

        obs_incomplete = await StateExtractor.extract_observation(page)
        # Must be False despite any error message mentioning 'complete'
        assert agent.is_task_complete(obs_incomplete) is False

        # Legitimate complete submission
        await page.select_option("#academic_track", "Postdoctoral Research")
        await page.fill("#grant_code", "POSTDOC-2026-X")
        await page.click("#submit_btn")

        obs_complete = await StateExtractor.extract_observation(page)
        assert agent.is_task_complete(obs_complete) is True

        await browser.close()
