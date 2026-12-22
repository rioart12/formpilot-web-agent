"""
Step 3 Test Suite: User Model, Persistence, Invariant Enforcement, and Brain Integration.

Verifies:
1. KnowledgeItem creation & structure.
2. File-based persistence and reload across process boundaries.
3. Retrieval by category.
4. Retrieval by scope and scope isolation.
5. OBSERVED state lifecycle.
6. INFERRED state lifecycle.
7. CANDIDATE state promotion.
8. Explicit user confirmation transition.
9. CRITICAL INVARIANT: Prevention of implicit confirmation from INFERRED to CONFIRMED.
10. Explicit superseding of obsolete knowledge.
11. Conflicting preferences resolution (Old -> SUPERSEDED, New -> CONFIRMED).
12. PersonalBrain integration (retrieval in UNDERSTAND and PLAN stages).
13. Environment-scoped knowledge does NOT leak into universal user scope.
14. FastAPI knowledge API endpoints (list, confirm).
"""

import tempfile
from pathlib import Path
import pytest
import httpx

from agent.brain.models import AgentTask, TaskStatus, TaskStage
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.base import BaseCapability
from agent.capabilities.registry import CapabilityRegistry
from agent.user_model.models import (
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeScope,
    KnowledgeStatus,
)
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore


@pytest.fixture
def temp_store():
    """Provides a fresh UserModelStore backed by a temporary file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        storage_path = Path(tmpdir) / "test_user_model.json"
        store = UserModelStore(storage_path=storage_path)
        yield store


@pytest.fixture
def user_service(temp_store):
    """Provides a fresh UserModelService with isolated temporary storage."""
    return UserModelService(store=temp_store)


# ---------------------------------------------------------------------------
# 1. KnowledgeItem Creation
# ---------------------------------------------------------------------------

def test_create_knowledge_item():
    item = KnowledgeItem(
        key="preferred_editor",
        value="neovim",
        category=KnowledgeCategory.PREFERENCE,
        scope=KnowledgeScope.USER,
    )
    assert item.id.startswith("KN_")
    assert item.key == "preferred_editor"
    assert item.value == "neovim"
    assert item.status == KnowledgeStatus.OBSERVED
    assert item.confidence == 1.0
    assert item.created_at > 0
    assert item.updated_at >= item.created_at
    d = item.to_dict()
    assert d["key"] == "preferred_editor"
    assert d["category"] == "PREFERENCE"
    assert d["scope"] == "USER"


# ---------------------------------------------------------------------------
# 2. Persistence and Reload Across Process Boundaries
# ---------------------------------------------------------------------------

def test_persist_and_reload_knowledge(temp_store):
    item = KnowledgeItem(
        key="research_report_destination",
        value="Research/",
        category=KnowledgeCategory.PREFERENCE,
        scope=KnowledgeScope.USER,
        status=KnowledgeStatus.CONFIRMED,
    )
    temp_store.save(item)

    # Instantiate a completely new store pointing to the same file
    new_store = UserModelStore(storage_path=temp_store.storage_path)
    loaded_item = new_store.get(item.id)
    assert loaded_item is not None
    assert loaded_item.key == "research_report_destination"
    assert loaded_item.value == "Research/"
    assert loaded_item.status == KnowledgeStatus.CONFIRMED


# ---------------------------------------------------------------------------
# 3. Retrieval by Category
# ---------------------------------------------------------------------------

def test_retrieve_by_category(user_service):
    user_service.add_confirmed("author_name", "Alex", category=KnowledgeCategory.PREFERENCE)
    user_service.add_confirmed("current_focus", "PCA Engine", category=KnowledgeCategory.PROJECT)
    user_service.add_confirmed("max_budget", 500, category=KnowledgeCategory.CONSTRAINT)

    prefs = user_service.list_by_category(KnowledgeCategory.PREFERENCE)
    assert len(prefs) == 1
    assert prefs[0].key == "author_name"

    projects = user_service.list_by_category(KnowledgeCategory.PROJECT)
    assert len(projects) == 1
    assert projects[0].key == "current_focus"

    constraints = user_service.list_by_category(KnowledgeCategory.CONSTRAINT)
    assert len(constraints) == 1
    assert constraints[0].key == "max_budget"


# ---------------------------------------------------------------------------
# 4. Retrieval by Scope
# ---------------------------------------------------------------------------

def test_retrieve_by_scope(user_service):
    user_service.add_confirmed("user_pref", "dark_mode", scope=KnowledgeScope.USER)
    user_service.add_confirmed("project_repo", "git@github.com", scope=KnowledgeScope.PROJECT, scope_id="ProjectA")
    user_service.add_confirmed("env_token", "xyz", scope=KnowledgeScope.ENVIRONMENT, scope_id="staging.internal")

    user_items = user_service.list_by_scope(KnowledgeScope.USER)
    assert len(user_items) == 1
    assert user_items[0].key == "user_pref"

    proj_items = user_service.list_by_scope(KnowledgeScope.PROJECT, scope_id="ProjectA")
    assert len(proj_items) == 1
    assert proj_items[0].key == "project_repo"


# ---------------------------------------------------------------------------
# 5. OBSERVED State
# ---------------------------------------------------------------------------

def test_observed_state(user_service):
    item = user_service.add_observed(
        key="recent_download_dir",
        value="Downloads/",
        source="browser_interaction",
        evidence=["user clicked download at 10:00"],
    )
    assert item.status == KnowledgeStatus.OBSERVED
    assert item.confidence == 0.8
    assert item.source == "browser_interaction"
    assert len(item.evidence) == 1


# ---------------------------------------------------------------------------
# 6. INFERRED State
# ---------------------------------------------------------------------------

def test_inferred_state(user_service):
    item = user_service.propose_inferred(
        key="preferred_doc_format",
        value="DOCX",
        confidence=0.65,
        source="repeated_exports",
        evidence=["exported docx 3 times"],
    )
    assert item.status == KnowledgeStatus.INFERRED
    assert item.confidence == 0.65
    assert item.source == "repeated_exports"


# ---------------------------------------------------------------------------
# 7. CANDIDATE State
# ---------------------------------------------------------------------------

def test_candidate_state_promotion(user_service):
    item = user_service.propose_inferred("preferred_doc_format", "DOCX", confidence=0.7)
    promoted = user_service.promote_to_candidate(item.id, reason="Pattern observed repeatedly")
    assert promoted.status == KnowledgeStatus.CANDIDATE
    assert "promoted_to_candidate: Pattern observed repeatedly" in promoted.evidence


# ---------------------------------------------------------------------------
# 8. Confirmation Transition
# ---------------------------------------------------------------------------

def test_confirmation_transition(user_service):
    item = user_service.add_observed("report_folder", "Research/")
    candidate = user_service.promote_to_candidate(item.id)
    confirmed = user_service.confirm_candidate(candidate.id, source="user_clicked_confirm_button")

    assert confirmed.status == KnowledgeStatus.CONFIRMED
    assert confirmed.confidence == 1.0
    assert confirmed.source == "user_clicked_confirm_button"


# ---------------------------------------------------------------------------
# 9. CRITICAL: Prevention of Implicit Confirmation
# ---------------------------------------------------------------------------

def test_prevention_of_implicit_confirmation(user_service):
    """
    INFERRED knowledge must NEVER be confirmed directly without passing through
    the CANDIDATE review gate.
    """
    inferred = user_service.propose_inferred("inferred_pref", "value123")

    with pytest.raises(ValueError, match="Cannot directly confirm INFERRED knowledge"):
        user_service.confirm_candidate(inferred.id)

    # Verify status did not change
    check = user_service.get_item(inferred.id)
    assert check.status == KnowledgeStatus.INFERRED

    # Verify INFERRED knowledge is not returned as confirmed preference
    confirmed = user_service.get_confirmed("inferred_pref")
    assert confirmed is None


# ---------------------------------------------------------------------------
# 10. Supersede Old Knowledge
# ---------------------------------------------------------------------------

def test_supersede_old_knowledge(user_service):
    item = user_service.add_confirmed("old_key", "old_value")
    user_service.supersede(old_id=item.id, new_id="KN_replacement")

    reloaded = user_service.get_item(item.id)
    assert reloaded.status == KnowledgeStatus.SUPERSEDED
    assert "superseded_by: KN_replacement" in reloaded.evidence


# ---------------------------------------------------------------------------
# 11. Conflicting Preferences
# ---------------------------------------------------------------------------

def test_conflicting_preferences_resolution(user_service):
    # Initial preference confirmed:
    item_old = user_service.add_confirmed("research_destination", "Research/")
    assert user_service.get_confirmed("research_destination").value == "Research/"

    # Later user says: "Mulai sekarang paper gue taruh di Papers."
    item_new = user_service.add_confirmed("research_destination", "Papers/", source="user_voice_override")

    # Old preference must be SUPERSEDED:
    old_reloaded = user_service.get_item(item_old.id)
    assert old_reloaded.status == KnowledgeStatus.SUPERSEDED

    # New preference must be CONFIRMED and link to superseded item:
    assert item_new.status == KnowledgeStatus.CONFIRMED
    assert item_new.supersedes == item_old.id
    assert user_service.get_confirmed("research_destination").value == "Papers/"


# ---------------------------------------------------------------------------
# 12. Environment-Scoped Knowledge Does Not Become Universal
# ---------------------------------------------------------------------------

def test_environment_scoped_knowledge_isolation(user_service):
    """
    ENVIRONMENT-specific knowledge (e.g. website quirk) must NOT be returned
    as universal user preference.
    """
    # Environment-specific quirk:
    user_service.add_confirmed(
        key="must_click_continue_first",
        value=True,
        category=KnowledgeCategory.WORKFLOW,
        scope=KnowledgeScope.ENVIRONMENT,
        scope_id="portal.example.com",
    )

    # Universal user preference:
    user_service.add_confirmed(
        key="preferred_language",
        value="Indonesian",
        category=KnowledgeCategory.PREFERENCE,
        scope=KnowledgeScope.USER,
    )

    # Universal search for general task:
    general_results = user_service.find_relevant("continue form in portal")
    general_keys = [i.key for i in general_results]
    # Environment quirk MUST NOT be included in universal user query!
    assert "must_click_continue_first" not in general_keys

    # Environment-specific search with scope_id:
    env_results = user_service.find_relevant(
        "continue",
        scope=KnowledgeScope.ENVIRONMENT,
        scope_id="portal.example.com",
    )
    env_keys = [i.key for i in env_results]
    assert "must_click_continue_first" in env_keys


# ---------------------------------------------------------------------------
# 13. PersonalBrain Can Retrieve Confirmed User Knowledge
# ---------------------------------------------------------------------------

class _StubSuccessCapability(BaseCapability):
    @property
    def name(self) -> str:
        return "stub_success"

    @property
    def description(self) -> str:
        return "Stub capability"

    @property
    def status(self):
        from agent.brain.models import CapabilityStatus
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task, event_bus):
        return {"success": True}, {"verified": True, "method": "stub", "evidence": {}}


@pytest.mark.asyncio
async def test_personal_brain_retrieves_user_knowledge(user_service):
    """
    Verifies that PersonalBrain queries the User Model in the UNDERSTAND stage,
    enriches the task context and profile, and incorporates it into the plan.
    """
    user_service.add_confirmed(
        key="research_report_destination",
        value="Research/",
        category=KnowledgeCategory.PREFERENCE,
        scope=KnowledgeScope.USER,
    )

    brain = PersonalBrain(user_model=user_service)
    # Register stub capability
    brain.registry._capabilities = {"stub_success": _StubSuccessCapability()}

    task = AgentTask(user_input="Buat laporan eksperimen baru dengan research_report_destination")
    brain._tasks[task.task_id] = task

    # Run loop directly
    await brain._run_loop(task, {})

    assert task.status == TaskStatus.COMPLETED
    # Verify user_knowledge was retrieved into context:
    assert "user_knowledge" in task.context
    kn_list = task.context["user_knowledge"]
    assert len(kn_list) >= 1
    assert any(k["key"] == "research_report_destination" and k["value"] == "Research/" for k in kn_list)

    # Verify user_profile was populated in context for downstream capabilities:
    assert task.context["user_profile"]["research_report_destination"] == "Research/"

    # Verify plan incorporates learned preference:
    assert any("research_report_destination = 'Research/'" in p for p in task.plan)


# ---------------------------------------------------------------------------
# 14. API Endpoints
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_knowledge_endpoints():
    from backend.main import app, _brain

    # Seed an item in _brain.user_model
    candidate = _brain.user_model.add_observed("api_test_pref", "val_xyz")
    _brain.user_model.promote_to_candidate(candidate.id)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # List items
        res = await client.get("/api/agent/knowledge")
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        assert any(item["key"] == "api_test_pref" for item in data)

        # Confirm item
        confirm_res = await client.post(f"/api/agent/knowledge/{candidate.id}/confirm")
        assert confirm_res.status_code == 200
        confirm_data = confirm_res.json()
        assert confirm_data["status"] == "confirmed"
        assert confirm_data["item"]["status"] == "CONFIRMED"
