"""
Step 4 Test Suite: Experience Engine, Reflection, Retrieval, Isolation, and Brain Integration.

Verifies:
1. ExperienceRecord creation & schema validation.
2. JSON-backed persistence and reload across process boundaries.
3. Candidate lifecycle transitions (CANDIDATE -> VALIDATED -> CONFIRMED).
4. Routine successful task does NOT automatically create experience.
5. User correction creates experience candidate.
6. Failed task followed by successful recovery creates experience candidate.
7. Experience retrieval by task signature and lexical relevance.
8. Scope matching across USER, TASK, and ENVIRONMENT.
9. Cross-environment isolation: environment quirks do NOT leak into generic queries.
10. Conflicting experience handling (superseding).
11. Superseded experience remains persisted for provenance audit.
12. Experience reuse increments use_count and updates last_used_at.
13. PersonalBrain retrieves relevant experience and applies to plan.
14. PersonalBrain reflection creates candidate on correction.
15. Invariant: Experience does NOT automatically become User Model preference.
16. Security & Privacy: Passwords, tokens, and secrets are sanitized.
17. End-to-end Demo Scenario:
    Interaction 1: "Organize my research reports" -> user correction "Put AI papers under Research/AI/" -> Candidate created.
    Interaction 2: "Organize these new AI papers" -> Prior experience retrieved and applied to plan.
"""

import tempfile
from pathlib import Path
import pytest
import httpx

from agent.brain.models import AgentTask, TaskStatus, TaskStage
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.base import BaseCapability
from agent.experience.models import (
    ExperienceRecord,
    ExperienceScope,
    ExperienceStatus,
    FeedbackType,
    UserFeedback,
    sanitize_sensitive_data,
)
from agent.experience.reflection import ReflectionEngine
from agent.experience.service import ExperienceService
from agent.experience.store import ExperienceStore
from agent.user_model.models import KnowledgeCategory
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore


@pytest.fixture
def temp_exp_store():
    """Provides an isolated ExperienceStore backed by a temporary JSON file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        storage_path = Path(tmpdir) / "test_experiences.json"
        store = ExperienceStore(storage_path=storage_path)
        yield store


@pytest.fixture
def exp_service(temp_exp_store):
    """Provides a fresh ExperienceService with isolated temporary storage."""
    return ExperienceService(store=temp_exp_store)


@pytest.fixture
def temp_user_service():
    """Provides an isolated UserModelService backed by a temporary JSON file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        storage_path = Path(tmpdir) / "test_user_model.json"
        store = UserModelStore(storage_path=storage_path)
        yield UserModelService(store=store)


# ---------------------------------------------------------------------------
# 1. ExperienceRecord Creation
# ---------------------------------------------------------------------------

def test_create_experience_record():
    record = ExperienceRecord(
        task_signature="organize_research_papers",
        task_description="Organize my research reports",
        lessons=["Consider Research/AI/ for AI papers"],
        scope=ExperienceScope.TASK,
        confidence=0.85,
    )
    assert record.id.startswith("EXP_")
    assert record.task_signature == "organize_research_papers"
    assert record.status == ExperienceStatus.CANDIDATE
    assert record.use_count == 0
    assert record.last_used_at is None
    d = record.to_dict()
    assert d["status"] == "CANDIDATE"
    assert d["scope"] == "TASK"


# ---------------------------------------------------------------------------
# 2. JSON Persistence and Reload
# ---------------------------------------------------------------------------

def test_persist_and_reload_experience(temp_exp_store):
    record = ExperienceRecord(
        task_signature="download_financial_dataset",
        task_description="Download Q3 report",
        lessons=["Requires clicking accept terms checkbox first"],
        scope=ExperienceScope.ENVIRONMENT,
        scope_id="financials.sec.gov",
        confidence=0.90,
    )
    temp_exp_store.save(record)

    new_store = ExperienceStore(storage_path=temp_exp_store.storage_path)
    loaded = new_store.get(record.id)
    assert loaded is not None
    assert loaded.task_signature == "download_financial_dataset"
    assert loaded.scope == ExperienceScope.ENVIRONMENT
    assert loaded.scope_id == "financials.sec.gov"
    assert loaded.lessons == ["Requires clicking accept terms checkbox first"]


# ---------------------------------------------------------------------------
# 3. Candidate Lifecycle Transitions
# ---------------------------------------------------------------------------

def test_experience_lifecycle_transitions(exp_service):
    record = ExperienceRecord(
        task_signature="test_task",
        task_description="Testing transitions",
        lessons=["Lesson 1"],
    )
    candidate = exp_service.create_candidate(record)
    assert candidate.status == ExperienceStatus.CANDIDATE

    validated = exp_service.validate_experience(candidate.id, source="user_verification")
    assert validated.status == ExperienceStatus.VALIDATED
    assert "validated_by: user_verification" in validated.evidence

    confirmed = exp_service.confirm_experience(validated.id, source="explicit_user_ok")
    assert confirmed.status == ExperienceStatus.CONFIRMED
    assert confirmed.confidence == 1.0


# ---------------------------------------------------------------------------
# 4. Routine Successful Task Does NOT Create Experience
# ---------------------------------------------------------------------------

def test_routine_task_skips_experience():
    engine = ReflectionEngine()
    routine_task = AgentTask(
        user_input="Open Google",
        status=TaskStatus.COMPLETED,
    )
    routine_task.result = {"success": True}

    candidate = engine.reflect(routine_task)
    assert candidate is None


# ---------------------------------------------------------------------------
# 5. User Correction Creates Experience Candidate
# ---------------------------------------------------------------------------

def test_user_correction_creates_candidate():
    engine = ReflectionEngine()
    task = AgentTask(
        user_input="Organize my research reports",
        status=TaskStatus.COMPLETED,
    )
    task.result = {"success": True, "target": "Downloads/"}
    feedback = {
        "type": "CORRECTION",
        "message": "Put AI papers under Research/AI/",
    }

    candidate = engine.reflect(task, feedback=feedback)
    assert candidate is not None
    assert candidate.status == ExperienceStatus.CANDIDATE
    assert candidate.source == "user_correction"
    assert any("Research/AI/" in l for l in candidate.lessons)


# ---------------------------------------------------------------------------
# 6. Failed Task Followed by Recovery Creates Experience
# ---------------------------------------------------------------------------

def test_recovered_task_creates_candidate():
    engine = ReflectionEngine()
    task = AgentTask(
        user_input="Submit corporate permit request",
        status=TaskStatus.COMPLETED,
    )
    task.result = {
        "success": True,
        "recovered": True,
        "recovery_attempts": 2,
        "recovery_reason": "switched to fallback modal selector",
    }

    candidate = engine.reflect(task)
    assert candidate is not None
    assert candidate.status == ExperienceStatus.CANDIDATE
    assert candidate.source == "recovery_adaptation"
    assert "switched to fallback modal selector" in candidate.lessons[0]


# ---------------------------------------------------------------------------
# 7. Experience Retrieval by Task Signature
# ---------------------------------------------------------------------------

def test_retrieval_by_task_signature(exp_service):
    exp_service.create_candidate(
        ExperienceRecord(
            task_signature="organize_research_papers",
            task_description="Organize research papers",
            lessons=["Store in Research/AI/"],
            status=ExperienceStatus.VALIDATED,
        )
    )
    exp_service.create_candidate(
        ExperienceRecord(
            task_signature="download_bank_statement",
            task_description="Download bank statement",
            lessons=["Use PDF format"],
            status=ExperienceStatus.VALIDATED,
        )
    )

    matches = exp_service.find_relevant(
        task_signature="organize_research_papers",
        task_description="Organize my new papers",
    )
    assert len(matches) > 0
    top_exp, top_score = matches[0]
    assert top_exp.task_signature == "organize_research_papers"
    assert top_score > 0.4


# ---------------------------------------------------------------------------
# 8. Scope Matching & Cross-Environment Isolation
# ---------------------------------------------------------------------------

def test_cross_environment_isolation(exp_service):
    """
    Experience learned on portal.example.com must NOT leak into universal queries
    or other environments.
    """
    # Environment quirk on portal.example.com
    exp_service.create_candidate(
        ExperienceRecord(
            task_signature="submit_grant_application",
            task_description="Submit grant on portal",
            lessons=["Must select Grant Category before Next button is enabled"],
            scope=ExperienceScope.ENVIRONMENT,
            scope_id="portal.example.com",
            status=ExperienceStatus.CONFIRMED,
        )
    )

    # Universal query for general task:
    general_matches = exp_service.find_relevant(
        task_signature="submit_grant_application",
        task_description="Submit grant on different site",
        scope=None,
    )
    assert len(general_matches) == 0  # Environment experience isolated!

    # Query with matching environment:
    env_matches = exp_service.find_relevant(
        task_signature="submit_grant_application",
        task_description="Submit grant on portal",
        scope=ExperienceScope.ENVIRONMENT,
        scope_id="portal.example.com",
    )
    assert len(env_matches) == 1
    assert env_matches[0][0].scope_id == "portal.example.com"


# ---------------------------------------------------------------------------
# 9. Conflicting Experience Handling & Superseding
# ---------------------------------------------------------------------------

def test_conflicting_experiences_superseding(exp_service):
    # Old experience
    old_exp = exp_service.create_candidate(
        ExperienceRecord(
            task_signature="store_weekly_log",
            task_description="Save weekly logs",
            lessons=["Save to Logs/2025/"],
            status=ExperienceStatus.CONFIRMED,
        )
    )

    # New conflicting experience confirmed
    new_exp = exp_service.create_candidate(
        ExperienceRecord(
            task_signature="store_weekly_log",
            task_description="Save weekly logs",
            lessons=["Save to Logs/2026/"],
            status=ExperienceStatus.CANDIDATE,
        )
    )
    confirmed_new = exp_service.confirm_experience(new_exp.id)

    # Old experience must be marked SUPERSEDED
    reloaded_old = exp_service.get_experience(old_exp.id)
    assert reloaded_old.status == ExperienceStatus.SUPERSEDED
    assert "superseded_by" in reloaded_old.evidence[0]
    assert confirmed_new.supersedes == old_exp.id

    # Active search should only return the new confirmed experience
    active_matches = exp_service.find_relevant(
        task_signature="store_weekly_log",
        task_description="Save weekly logs",
    )
    assert len(active_matches) == 1
    assert active_matches[0][0].id == confirmed_new.id


# ---------------------------------------------------------------------------
# 10. Experience Reuse Increments use_count
# ---------------------------------------------------------------------------

def test_experience_reuse_increments_use_count(exp_service):
    record = exp_service.create_candidate(
        ExperienceRecord(
            task_signature="backup_database",
            task_description="Backup primary database",
            lessons=["Compress using zstd"],
            status=ExperienceStatus.CONFIRMED,
        )
    )
    assert record.use_count == 0

    exp_service.record_usage(record.id)
    reloaded = exp_service.get_experience(record.id)
    assert reloaded.use_count == 1
    assert reloaded.last_used_at is not None


# ---------------------------------------------------------------------------
# 11. Security & Privacy Sanitization
# ---------------------------------------------------------------------------

def test_security_sanitization():
    dirty_context = {
        "user_token": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.secret123",
        "api_key": "sk-live-999238472398472394",
        "admin_password": "supersecretpassword",
        "safe_key": "normal_value",
    }
    sanitized = sanitize_sensitive_data(dirty_context)
    assert sanitized["user_token"] == "[REDACTED]"
    assert sanitized["api_key"] == "[REDACTED]"
    assert sanitized["admin_password"] == "[REDACTED]"
    assert sanitized["safe_key"] == "normal_value"


# ---------------------------------------------------------------------------
# 12. Invariant: Experience Does NOT Automatically Become User Model Preference
# ---------------------------------------------------------------------------

def test_experience_does_not_mutate_user_model(exp_service, temp_user_service):
    """
    Creating an experience candidate or confirmed experience must NEVER
    automatically add or confirm an item in the UserModelService.
    """
    record = exp_service.create_candidate(
        ExperienceRecord(
            task_signature="organize_papers",
            task_description="Organize research papers",
            lessons=["Put AI papers under Research/AI/"],
        )
    )
    exp_service.confirm_experience(record.id)

    # User Model must remain completely untouched!
    user_model_items = temp_user_service.list_items()
    assert len(user_model_items) == 0


# ---------------------------------------------------------------------------
# 13. End-to-End Demo Scenario & PersonalBrain Integration
# ---------------------------------------------------------------------------

class _StubCapability(BaseCapability):
    @property
    def name(self) -> str:
        return "stub_capability"

    @property
    def description(self) -> str:
        return "Stub capability for demo tests"

    @property
    def status(self):
        from agent.brain.models import CapabilityStatus
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task, event_bus):
        return {"success": True}, {"verified": True, "method": "stub", "evidence": {}}


@pytest.mark.asyncio
async def test_demo_scenario_two_interactions(exp_service, temp_user_service):
    """
    Deterministic Demo Scenario:
    Interaction 1: User asks "Organize my research reports."
                   Agent executes.
                   User gives correction: "Put AI papers under Research/AI/."
                   Reflection generates Experience Candidate.
                   User Model is NOT automatically modified.

    Interaction 2: User asks "Organize these new AI papers."
                   Experience retrieval finds previous candidate.
                   Plan incorporates prior experience: Research/AI/.
    """
    brain = PersonalBrain(
        user_model=temp_user_service,
        experience_service=exp_service,
        reflection_engine=ReflectionEngine(),
    )
    brain.registry._capabilities = {"stub": _StubCapability()}

    # === Interaction 1 ===
    task1 = AgentTask(user_input="Organize my research reports")
    brain._tasks[task1.task_id] = task1
    await brain._run_loop(task1, {})

    # User corrects the agent
    candidate = await brain.record_task_feedback(
        task_id=task1.task_id,
        feedback={
            "type": "CORRECTION",
            "message": "Put AI papers under Research/AI/",
        },
    )
    assert candidate is not None
    assert candidate.status == ExperienceStatus.CANDIDATE
    assert "Research/AI/" in candidate.lessons[0]

    # Invariant check: User Model remains unpolluted
    assert len(temp_user_service.list_items()) == 0

    # === Interaction 2 ===
    task2 = AgentTask(user_input="Organize these new AI papers")
    brain._tasks[task2.task_id] = task2
    await brain._run_loop(task2, {})

    # Verify prior experience was retrieved during understand
    assert len(task2.context.get("relevant_experiences", [])) >= 1
    retrieved = task2.context["relevant_experiences"][0]
    assert retrieved["id"] == candidate.id

    # Verify plan applied prior experience
    assert any("Apply prior experience" in step and "Research/AI/" in step for step in task2.plan)


# ---------------------------------------------------------------------------
# 14. API Endpoints
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_experience_endpoints():
    from backend.main import app, _brain

    # Seed an experience in _brain.experience_service
    exp = _brain.experience_service.create_candidate(
        ExperienceRecord(
            task_signature="api_exp_test",
            task_description="API test interaction",
            lessons=["Use API endpoint"],
        )
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # List experiences
        res = await client.get("/api/agent/experiences")
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        assert any(item["id"] == exp.id for item in data)

        # Get single experience
        res_single = await client.get(f"/api/agent/experiences/{exp.id}")
        assert res_single.status_code == 200
        assert res_single.json()["id"] == exp.id

        # Validate experience
        res_val = await client.post(f"/api/agent/experiences/{exp.id}/validate")
        assert res_val.status_code == 200
        val_data = res_val.json()
        assert val_data["status"] == "validated"
        assert val_data["item"]["status"] == "VALIDATED"
