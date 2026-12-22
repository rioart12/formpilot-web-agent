"""
Unit Tests for Stage 7: B3 Random Exploration Agent
Verifies safe candidate generation, seed reproducibility, absence of info gain / graphs,
verified restoration attempts, and probe budget adherence.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.state.models import FormObservation, FormFieldState
from asd_agent.agents.random_explorer import RandomExplorationAgent
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.fixture
def mock_logger():
    meta = ExperimentMetadata(
        run_id="TEST_B3_001",
        agent_name="B3_RANDOM_EXPLORER",
        form_id="F2_CONDITIONAL",
        task_id="TASK_02",
        random_seed=42,
    )
    return RunLogger(metadata=meta)


def test_random_explorer_selects_only_safe_actions(mock_logger):
    """Verifies that generated candidate actions are strictly safe operations, never submit/commit."""
    agent = RandomExplorationAgent(
        user_profile={},
        task_instruction="Explore form",
        logger=mock_logger,
        random_seed=42,
    )

    obs = FormObservation(
        url="http://test.local",
        fields={
            "applicant_type": FormFieldState(
                field_id="applicant_type",
                tag="select",
                visible=True,
                enabled=True,
                options=["", "Student", "Professional"],
            ),
            "is_citizen": FormFieldState(
                field_id="is_citizen",
                tag="input",
                role="checkbox",
                visible=True,
                enabled=True,
            ),
            "submit_btn": FormFieldState(
                field_id="submit_btn",
                tag="button",
                role="button",
                visible=True,
                enabled=True,
            ),
        },
    )

    candidates = agent.generate_safe_candidate_actions(obs)
    assert len(candidates) > 0

    for act in candidates:
        assert act.op in ("select", "fill", "toggle", "click", "clear")
        assert act.action_type == "exploration"
        assert "submit" not in act.op.lower()
        assert "submit" not in act.target.lower()


def test_random_explorer_is_seed_reproducible(mock_logger):
    """Verifies that identical random seeds generate identical action selection sequences."""
    agent1 = RandomExplorationAgent(
        user_profile={},
        task_instruction="Test reproducibility",
        logger=mock_logger,
        random_seed=1337,
    )
    agent2 = RandomExplorationAgent(
        user_profile={},
        task_instruction="Test reproducibility",
        logger=mock_logger,
        random_seed=1337,
    )

    obs = FormObservation(
        url="http://test.local",
        fields={
            "applicant_type": FormFieldState(
                field_id="applicant_type",
                tag="select",
                visible=True,
                enabled=True,
                options=["", "OptA", "OptB", "OptC"],
            ),
            "region": FormFieldState(
                field_id="region",
                tag="select",
                visible=True,
                enabled=True,
                options=["", "North", "South", "East", "West"],
            ),
        },
    )

    candidates1 = agent1.generate_safe_candidate_actions(obs)
    candidates2 = agent2.generate_safe_candidate_actions(obs)

    seq1 = [agent1.rng.choice(candidates1).value for _ in range(5)]
    seq2 = [agent2.rng.choice(candidates2).value for _ in range(5)]

    assert seq1 == seq2


def test_random_explorer_does_not_use_information_gain(mock_logger):
    """Scientific constraint check: B3 must NOT use info gain, entropy, or uncertainty scores."""
    agent = RandomExplorationAgent(
        user_profile={},
        task_instruction="Test constraints",
        logger=mock_logger,
        random_seed=42,
    )

    assert not hasattr(agent, "information_gain")
    assert not hasattr(agent, "estimate_information_gain")
    assert not hasattr(agent, "entropy")
    assert not hasattr(agent, "semantic_relevance_prior")


def test_random_explorer_does_not_build_dependency_graph(mock_logger):
    """Scientific constraint check: B3 must NOT construct or update any dependency graph."""
    agent = RandomExplorationAgent(
        user_profile={},
        task_instruction="Test constraints",
        logger=mock_logger,
        random_seed=42,
    )

    assert not hasattr(agent, "learned_graph")
    assert not hasattr(agent, "dependency_edges")
    assert not hasattr(agent, "effect_learner")


@pytest.mark.asyncio
async def test_random_explorer_attempts_verified_restoration(mock_logger):
    """Verifies that an exploratory probe restores the previous value and verifies restoration."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()

    agent = RandomExplorationAgent(
        user_profile={"applicant_type": "Student"},
        task_instruction="Explore F2",
        logger=mock_logger,
        random_seed=42,
        max_steps=5,
        max_exploration_actions=1,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        await agent.run(page)
        await browser.close()

    # Must have performed at least 1 exploration action and 1 restoration action
    assert mock_logger.counts["exploration_actions"] == 1
    assert mock_logger.counts["restoration_actions"] == 1
    # Check that restoration was verified
    restoration_logged = any(
        e.get("restoration_verified") is True
        for e in mock_logger.events
    )
    assert restoration_logged is True


@pytest.mark.asyncio
async def test_random_explorer_respects_probe_budget(mock_logger):
    """Verifies that exploration stops strictly when max_exploration_actions is exhausted."""
    agent = RandomExplorationAgent(
        user_profile={},
        task_instruction="Budget test",
        logger=mock_logger,
        random_seed=42,
        max_steps=20,
        max_exploration_actions=3,
    )

    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        await agent.run(page)
        await browser.close()

    assert agent.exploration_count == 3
    assert mock_logger.counts["exploration_actions"] == 3
    assert mock_logger.counts["restoration_actions"] == 3
