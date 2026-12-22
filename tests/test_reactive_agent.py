"""
Unit Tests for Stage 6: B1 Reactive LLM Agent
Verifies observation-action loop, absence of dependency graph, budget limits, and safety guard enforcement.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.state.models import FormObservation, FormFieldState, Action
from asd_agent.agents.reactive_agent import ReactiveAgent
from asd_agent.probing.llm_provider import MockLLMProvider
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.fixture
def mock_logger():
    meta = ExperimentMetadata(
        run_id="TEST_B1_001",
        agent_name="B1_REACTIVE",
        form_id="F1_STATIC",
        task_id="TASK_01",
    )
    return RunLogger(metadata=meta)


@pytest.mark.asyncio
async def test_reactive_agent_selects_valid_action(mock_logger):
    """Verifies B1 selects a valid action based on current observation."""
    canned_action = {
        "action_op": "fill",
        "target_field_id": "full_name",
        "value": "Jane Doe",
        "rationale": "Filling required name field.",
    }
    provider = MockLLMProvider(canned_response_json=canned_action)

    agent = ReactiveAgent(
        user_profile={"full_name": "Jane Doe", "email": "jane@example.com"},
        task_instruction="Complete the job application.",
        logger=mock_logger,
        llm_provider=provider,
    )

    obs = FormObservation(
        url="http://test.local",
        fields={
            "full_name": FormFieldState(
                field_id="full_name", tag="input", visible=True, enabled=True, required=True
            )
        },
    )

    action = await agent.select_action(obs)
    assert action.op == "fill"
    assert action.target == "full_name"
    assert action.value == "Jane Doe"
    assert action.action_type == "execution"


def test_reactive_agent_does_not_use_dependency_graph(mock_logger):
    """Scientific constraint check: B1 must NOT maintain any dependency graph or causal model."""
    provider = MockLLMProvider()
    agent = ReactiveAgent(
        user_profile={},
        task_instruction="Test",
        logger=mock_logger,
        llm_provider=provider,
    )

    # Invariant: No learned graph or causal model attributes
    assert not hasattr(agent, "learned_graph")
    assert not hasattr(agent, "dependency_edges")
    assert not hasattr(agent, "effect_learner")
    assert not hasattr(agent, "information_gain")


@pytest.mark.asyncio
async def test_reactive_agent_observation_action_loop(mock_logger):
    """Tests multi-step execution loop on F1 static form."""
    form_path = (FORMS_DIR / "f1_static_job_app.html").resolve().as_uri()

    class SequenceProvider(MockLLMProvider):
        def __init__(self):
            super().__init__()
            self.actions = [
                {"action_op": "fill", "target_field_id": "full_name", "value": "Alice Doe"},
                {"action_op": "fill", "target_field_id": "email", "value": "alice@test.com"},
                {"action_op": "select", "target_field_id": "years_experience", "value": "2-4"},
                {"action_op": "click", "target_field_id": "submit_btn", "value": ""},
            ]
            self.idx = 0

        async def generate_text(self, prompt: str, temperature: float = 0.0) -> str:
            import json
            act = self.actions[min(self.idx, len(self.actions) - 1)]
            self.idx += 1
            return json.dumps(act)

    provider = SequenceProvider()
    agent = ReactiveAgent(
        user_profile={"full_name": "Alice Doe", "email": "alice@test.com", "years_experience": "2-4"},
        task_instruction="Apply for the position.",
        logger=mock_logger,
        llm_provider=provider,
        max_steps=10,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        success = await agent.run(page)
        await browser.close()

    assert success is True
    assert agent.step_count <= 5
    assert len(agent.history) >= 4


@pytest.mark.asyncio
async def test_reactive_agent_respects_action_budget(mock_logger):
    """Verifies that B1 strictly halts when max_steps is reached."""
    canned_action = {"action_op": "fill", "target_field_id": "full_name", "value": "Repeat"}
    provider = MockLLMProvider(canned_response_json=canned_action)

    agent = ReactiveAgent(
        user_profile={},
        task_instruction="Test budget",
        logger=mock_logger,
        llm_provider=provider,
        max_steps=3,
    )

    form_path = (FORMS_DIR / "f1_static_job_app.html").resolve().as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        success = await agent.run(page)
        await browser.close()

    assert success is False
    assert agent.step_count == 3


@pytest.mark.asyncio
async def test_reactive_agent_respects_safety_guard(mock_logger):
    """Verifies that premature submit actions on incomplete forms are blocked by SafetyGuard."""
    # Premature submit action
    canned_action = {"action_op": "submit", "target_field_id": "submit_btn", "value": ""}
    provider = MockLLMProvider(canned_response_json=canned_action)

    agent = ReactiveAgent(
        user_profile={},
        task_instruction="Premature submit test",
        logger=mock_logger,
        llm_provider=provider,
        max_steps=2,
    )

    form_path = (FORMS_DIR / "f1_static_job_app.html").resolve().as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        await agent.run(page)
        await browser.close()

    # SafetyGuard should have logged an invalid action
    assert mock_logger.counts["invalid_actions"] > 0
