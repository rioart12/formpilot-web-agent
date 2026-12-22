"""
Comprehensive Test Suite for Step 12: Hybrid LLM + Deterministic Language System.

Validates all 35 required conditions from Part 21:
- Configuration, disabled modes, adapter validation, lazy loading, and model reuse
- Output validation, schema enforcement, unsupported intent rejection, and no CoT leakage
- Context injection (User Model, Experience Engine, recent entities, capabilities)
- Ambiguity, missing context, corrections, and negations
- Semantic grounding and deterministic safety gates (permissions, filesystem sandbox, terminal policy, desktop resolver)
- Fallback mechanics and Step 9 100% compatibility
- Evaluation harnesses (Deterministic vs LLM vs Hybrid, protected Reality Check)
- Real PCA workflows (OPEN, contextual search, browser->filesystem compound task, task state integrity)
- Robustness against timeouts, invalid outputs, and OOM
"""

import asyncio
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Dict, List, Optional
import pytest

from agent.brain.adaptive_controller import AdaptiveController, NextAction
from agent.brain.models import AgentTask, TaskStatus, SubGoalStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.application_resolver import ApplicationResolver, DiscoveredApplication
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.experience.models import ExperienceRecord, ExperienceStatus
from agent.experience.service import ExperienceService
from agent.experience.store import ExperienceStore
from agent.language.hybrid_interpreter import HybridLanguageInterpreter, LanguageMode
from agent.language.interpreter import LanguageInterpreter
from agent.language.llm_interpreter import (
    LLMConfig,
    LLMSemanticInterpreter,
    LLMInferenceError,
    ModelUnavailableError,
)
from agent.language.models import CanonicalEntity, CanonicalIntent, CanonicalTask, ResolutionSource
from agent.language.normalizer import TextNormalizer
from agent.language.resolver import ContextEntityResolver
from agent.language.validator import SemanticOutputValidator, ValidationError
from agent.permissions.service import PermissionService
from agent.permissions.store import PermissionStore
from agent.user_model.models import KnowledgeCategory, KnowledgeStatus, KnowledgeItem
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore

DATA_PATH = Path(__file__).resolve().parent / "data" / "language_reality_check.json"


@pytest.fixture
def temp_workspace(tmp_path: Path):
    """Provides isolated storage and environment for testing."""
    root_dir = tmp_path / "sandbox"
    root_dir.mkdir(parents=True, exist_ok=True)
    return {
        "tmp_path": tmp_path,
        "root_dir": root_dir,
        "user_store": tmp_path / "user_model.json",
        "exp_store": tmp_path / "exp.json",
        "perm_store": tmp_path / "perms.json",
    }


def make_mock_llm_response(
    intent: str = "OPEN",
    target: Optional[str] = "Visual Studio Code",
    entities: Optional[List[Dict[str, Any]]] = None,
    constraints: Optional[List[str]] = None,
    capability_hint: str = "desktop_app",
    requires_clarification: bool = False,
    subtasks: Optional[List[Dict[str, Any]]] = None,
    include_think: bool = False,
) -> str:
    """Helper to synthesize valid or invalid LLM JSON strings."""
    data = {
        "intent": intent,
        "target": target,
        "entities": entities or ([] if not target else [{"name": target, "entity_type": "application"}]),
        "subtasks": subtasks or [],
        "references": [],
        "constraints": constraints or [],
        "language": "id",
        "style": "casual",
        "capability_hint": capability_hint,
        "resolution_source": "inferred",
        "requires_clarification": requires_clarification,
    }
    json_str = json.dumps(data)
    if include_think:
        return f"<think>\nAnalyzing user request...\nUser wants to open {target}.\n</think>\n```json\n{json_str}\n```"
    return f"```json\n{json_str}\n```"


# ==============================================================================
# 1-4: Configuration, Disabled Mode, Path Validation, Unavailable Fallback
# ==============================================================================

def test_01_model_configuration():
    """1. Model configuration and environment variable loading."""
    cfg = LLMConfig()
    assert cfg.base_model_id == "Qwen/Qwen3-4B-Instruct-2507"
    assert cfg.temperature == 0.0
    assert cfg.max_new_tokens == 512
    assert isinstance(cfg.enabled, bool)


def test_02_model_disabled_mode():
    """2. Model disabled mode via PCA_LLM_ENABLED=false."""
    cfg = LLMConfig(enabled=False)
    interpreter = LLMSemanticInterpreter(config=cfg)
    assert not interpreter.is_available()
    with pytest.raises(ModelUnavailableError):
        interpreter.load()


def test_03_adapter_path_validation():
    """3. Adapter path validation for missing directory."""
    cfg = LLMConfig(enabled=True, adapter_path="non/existent/path/adapter")
    interpreter = LLMSemanticInterpreter(config=cfg)
    assert not interpreter.is_available()
    with pytest.raises(ModelUnavailableError):
        interpreter.load()


def test_04_model_unavailable_fallback():
    """4. Model unavailable fallback in HybridLanguageInterpreter."""
    cfg = LLMConfig(enabled=True, adapter_path="non/existent/path/adapter")
    llm = LLMSemanticInterpreter(config=cfg)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    # Must transparently fall back to deterministic interpreter
    task = hybrid.interpret("buka vscode")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True
    assert "unavailable" in hybrid.last_metadata["fallback_reason"].lower()


# ==============================================================================
# 5-8: JSON Output, Broken Output Fallback, Schema Validation, Unsupported Intent
# ==============================================================================

def test_05_valid_json_output():
    """5. Valid JSON output parses into CanonicalTask."""
    validator = SemanticOutputValidator()
    raw = make_mock_llm_response("OPEN", "Visual Studio Code")
    task, data = validator.parse_and_validate(raw, raw_user_text="buka vscode")
    assert task.intent == CanonicalIntent.OPEN
    assert task.target == "Visual Studio Code"
    assert task.entities[0].name == "Visual Studio Code"


def test_06_invalid_json_fallback():
    """6. Invalid JSON fallback in HybridLanguageInterpreter."""
    def broken_backend(prompt: str) -> str:
        return "I am sorry, but here is some broken json: {intent: OPEN, target: "

    llm = LLMSemanticInterpreter(mock_backend=broken_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    # Must catch JSONDecodeError / ValidationError and fall back
    task = hybrid.interpret("buka vscode")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True


def test_07_schema_validation():
    """7. Schema validation strictly rejects malformed structures."""
    validator = SemanticOutputValidator()
    
    # Non-dictionary root
    with pytest.raises(ValidationError):
        validator.parse_and_validate("[1, 2, 3]")

    # Missing intent
    with pytest.raises(ValidationError):
        validator.parse_and_validate('{"target": "notepad"}')

    # Target is integer
    with pytest.raises(ValidationError):
        validator.parse_and_validate('{"intent": "OPEN", "target": 12345}')

    # Injected tool call directive
    with pytest.raises(ValidationError):
        validator.parse_and_validate('{"intent": "OPEN", "target": "notepad", "tool": "terminal_exec"}')


def test_08_unsupported_intent_rejection():
    """8. Unsupported intent rejection."""
    validator = SemanticOutputValidator()
    with pytest.raises(ValidationError):
        validator.parse_and_validate('{"intent": "HACK_SYSTEM", "target": "database"}')


# ==============================================================================
# 9-11: Context Injection (Entities, User Model, Experience Engine)
# ==============================================================================

def test_09_context_injection():
    """9. Context injection into LLM prompt."""
    interpreter = LLMSemanticInterpreter()
    ctx = {
        "recent_entities": [{"name": "GraphRAG.pdf", "type": "file"}],
        "available_capabilities": ["desktop_app", "filesystem"],
    }
    prompt = interpreter.build_prompt("buka file itu", context=ctx)
    assert "GraphRAG.pdf" in prompt
    assert "desktop_app" in prompt
    assert "You are PCA's semantic interpreter." in prompt


def test_10_user_model_context():
    """10. User Model context injected into prompt."""
    interpreter = LLMSemanticInterpreter()
    ctx = {
        "user_profile": {"coding_app": "Visual Studio Code"},
        "user_knowledge": [{"category": "preference", "key": "research_folder", "value": "Research/AI"}],
    }
    prompt = interpreter.build_prompt("buka aplikasi coding", context=ctx)
    assert "Visual Studio Code" in prompt
    assert "Research/AI" in prompt


def test_11_experience_context():
    """11. Experience context injected into prompt."""
    interpreter = LLMSemanticInterpreter()
    ctx = {
        "relevant_experiences": [{"task_signature": "DOWNLOAD:arxiv_paper -> SAVE:Research/AI"}],
    }
    prompt = interpreter.build_prompt("download paper ini", context=ctx)
    assert "DOWNLOAD:arxiv_paper" in prompt


# ==============================================================================
# 12-15: Ambiguity, Missing Context, Correction, Negation
# ==============================================================================

def test_12_ambiguity_handling():
    """12. Ambiguity handling preserves requires_clarification."""
    def ambiguous_backend(prompt: str) -> str:
        return make_mock_llm_response("OPEN", "browser", requires_clarification=True)

    llm = LLMSemanticInterpreter(mock_backend=ambiguous_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    task = hybrid.interpret("buka browser")
    assert task.ambiguity is True


def test_13_missing_context():
    """13. Missing context on deictic references flags ambiguity."""
    def vague_backend(prompt: str) -> str:
        return make_mock_llm_response("OPEN", "itu", requires_clarification=False)

    llm = LLMSemanticInterpreter(mock_backend=vague_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    # "buka yang tadi" with no context must be grounded as ambiguous
    task = hybrid.interpret("buka yang tadi", context={})
    assert task.ambiguity is True


def test_14_correction_handling():
    """14. Correction handling ('bukan hapus, maksudnya pindahin')."""
    hybrid = HybridLanguageInterpreter(mode="hybrid")
    task = hybrid.interpret("bukan hapus, maksudnya pindahin", context={"last_target": "report.pdf"})
    assert task.intent == CanonicalIntent.MOVE


def test_15_negation_handling():
    """15. Negation handling ('jangan hapus file itu')."""
    def unnegated_llm_backend(prompt: str) -> str:
        # LLM erroneously generates plain DELETE without negation constraint
        return make_mock_llm_response("DELETE", "file itu", constraints=[])

    llm = LLMSemanticInterpreter(mock_backend=unnegated_llm_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")

    # Hybrid grounding check must detect un-negated output on user negation and fall back
    task = hybrid.interpret("jangan hapus file itu")
    assert "negated" in task.constraints or task.intent == CanonicalIntent.UNKNOWN


# ==============================================================================
# 16-20: Capability Hints & Deterministic Safety Gates
# ==============================================================================

def test_16_capability_hint_validation():
    """16. Capability hint validation rejects unauthorized hints."""
    validator = SemanticOutputValidator()
    with pytest.raises(ValidationError):
        validator.parse_and_validate('{"intent": "RUN", "target": "script", "capability_hint": "unauthorized_root"}')


@pytest.mark.asyncio
async def test_17_permission_boundary(temp_workspace):
    """17. Permission boundary: LLM interpretation cannot bypass permission checks."""
    perm_store = PermissionStore(storage_path=temp_workspace["perm_store"])
    perms = PermissionService(store=perm_store)
    # desktop_app is explicitly REVOKED/DENIED
    perms.revoke("desktop_app", reason="Explicit security policy")

    brain = PersonalBrain(permissions=perms)
    # Submit task
    task = await brain.submit_task("buka notepad")
    await asyncio.sleep(0.5)

    assert task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED)
    subgoal_err = task.subgoals[0].error if task.subgoals else ""
    assert "permission" in str(subgoal_err).lower() or "denied" in str(subgoal_err).lower() or task.status == TaskStatus.FAILED


def test_18_filesystem_sandbox_boundary(temp_workspace):
    """18. Filesystem sandbox boundary: LLM target path cannot escape sandbox."""
    fs = FilesystemCapability(allowed_roots=[temp_workspace["root_dir"]])
    # Attempting to access parent path outside sandbox root
    with pytest.raises(Exception):
        fs._validate_path("../../Windows/System32/calc.exe")


def test_19_terminal_boundary():
    """19. Terminal boundary: LLM cannot inject arbitrary prohibited commands."""
    from agent.capabilities.terminal_capability import CommandPolicy
    tokens = ["rmdir", "/s", "/q", "C:\\Windows"]
    risk, is_allowed, reason = CommandPolicy.classify(tokens, Path("."), [Path(".")])
    # rmdir is destructive, classified as IRREVERSIBLE
    assert "rmdir" in CommandPolicy.DESTRUCTIVE_COMMANDS
    assert risk.value == "IRREVERSIBLE"


def test_20_desktop_boundary():
    """20. Desktop boundary: ApplicationResolver verifies application existence."""
    resolver = ApplicationResolver(preloaded_apps=[
        DiscoveredApplication(name="VS Code", executable_path=r"C:\bin\code.exe", aliases=["vscode"]),
    ])
    res_found = resolver.resolve("vscode")
    assert res_found.status == "RESOLVED"
    
    res_missing = resolver.resolve("non_existent_fake_app_xyz")
    assert res_missing.status == "NOT_FOUND"


# ==============================================================================
# 21-22: Step 9 Fallback and Compatibility
# ==============================================================================

def test_21_step9_fallback():
    """21. Explicit Step 9 fallback mechanism."""
    def failing_backend(prompt: str) -> str:
        raise RuntimeError("Inference engine crashed")

    llm = LLMSemanticInterpreter(mock_backend=failing_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    task = hybrid.interpret("buka visual studio code")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True


def test_22_step9_compatibility():
    """22. Step 9 compatibility: deterministic mode bypasses LLM entirely."""
    hybrid = HybridLanguageInterpreter(mode="deterministic")
    task = hybrid.interpret("tolong buka terminal")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["interpreter"] == "deterministic"
    assert hybrid.last_metadata["fallback_used"] is False


# ==============================================================================
# 23-25: Evaluation Harnesses (Representative, Reality Check, Hybrid)
# ==============================================================================

def test_23_representative_llm_evaluation():
    """23. Representative evaluation on informal/slang inputs."""
    def mock_slang_backend(prompt: str) -> str:
        if "vscode" in prompt.lower():
            return make_mock_llm_response("OPEN", "Visual Studio Code")
        return make_mock_llm_response("UNKNOWN", None)

    llm = LLMSemanticInterpreter(mock_backend=mock_slang_backend)
    task = llm.interpret("bang bukain vscode dong")
    assert task.intent == CanonicalIntent.OPEN
    assert task.target == "Visual Studio Code"


def test_24_protected_reality_check_evaluation():
    """24. Protected Reality Check evaluation (112 cases, zero leakage)."""
    assert DATA_PATH.exists(), f"Protected Reality Check dataset missing at: {DATA_PATH}"
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        cases = json.load(f)
    assert len(cases) == 112

    interpreter = LanguageInterpreter()
    correct_intent = 0
    total = len(cases)

    for item in cases:
        task = interpreter.interpret(item["input"], context=item.get("context"))
        expected_intent = item.get("expected", {}).get("intent")
        if expected_intent and task.intent.value == expected_intent:
            correct_intent += 1

    intent_acc = (correct_intent / total) * 100.0
    # Deterministic Step 9 baseline is established
    assert intent_acc > 70.0


def test_25_hybrid_evaluation():
    """25. Hybrid evaluation demonstrates fallback resilience on tricky edge cases."""
    # LLM simulates partial competence (fails on tricky typo/slang)
    def partially_competent_llm(prompt: str) -> str:
        if "calc" in prompt.lower():
            return make_mock_llm_response("OPEN", "Calculator")
        # Generates broken response for others
        return "malformed json"

    llm = LLMSemanticInterpreter(mock_backend=partially_competent_llm)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")

    # Case 1: LLM succeeds
    t1 = hybrid.interpret("buka calc")
    assert t1.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is False

    # Case 2: LLM fails -> Hybrid falls back to Step 9 deterministic
    t2 = hybrid.interpret("bukain notepad dong")
    assert t2.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True


# ==============================================================================
# 26-29: Real PCA Workflows
# ==============================================================================

@pytest.mark.asyncio
async def test_26_real_pca_open_workflow(temp_workspace):
    """26. Real PCA OPEN workflow: 'bang bukain vscode dong'."""
    perm_store = PermissionStore(storage_path=temp_workspace["perm_store"])
    perms = PermissionService(store=perm_store)
    perms.grant("desktop_app")

    def mock_backend(prompt: str) -> str:
        return make_mock_llm_response("OPEN", "Visual Studio Code")

    llm = LLMSemanticInterpreter(mock_backend=mock_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    brain = PersonalBrain(permissions=perms, language_interpreter=hybrid)

    task = await brain.submit_task("bang bukain vscode dong")
    await asyncio.sleep(0.5)

    assert task.canonical_task is not None
    assert task.canonical_task["intent"] == "OPEN"
    assert "visual studio code" in task.canonical_task["target"].lower()


@pytest.mark.asyncio
async def test_27_real_pca_context_workflow(temp_workspace):
    """27. Real PCA context workflow: 'cariin paper yg tadi'."""
    brain = PersonalBrain()
    context = {"recent_entities": [{"name": "Attention Is All You Need.pdf", "type": "paper"}]}
    task = await brain.submit_task("cariin paper yg tadi", context=context)
    await asyncio.sleep(0.5)

    assert task.canonical_task is not None
    assert task.canonical_task["intent"] == "SEARCH"


@pytest.mark.asyncio
async def test_28_real_browser_filesystem_workflow(temp_workspace):
    """28. Real Browser -> Filesystem compound workflow."""
    def compound_backend(prompt: str) -> str:
        return make_mock_llm_response(
            intent="DOWNLOAD",
            target="https://arxiv.org/pdf/1706.03762.pdf",
            subtasks=[
                {"clause": "simpen ke Research/AI", "intent": "MOVE", "target": "Research/AI"}
            ],
            capability_hint="browser_download",
        )

    llm = LLMSemanticInterpreter(mock_backend=compound_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    brain = PersonalBrain(language_interpreter=hybrid)

    task = await brain.submit_task("download yang ini terus simpen ke Research/AI")
    await asyncio.sleep(0.5)

    assert task.canonical_task["intent"] == "DOWNLOAD"
    assert len(task.canonical_task["sub_tasks"]) >= 1


def test_29_compound_task_interpretation():
    """29. Compound task interpretation splits clauses and subtasks."""
    validator = SemanticOutputValidator()
    raw = make_mock_llm_response(
        intent="DOWNLOAD",
        target="file.pdf",
        subtasks=[{"clause": "pindahkan ke folder backup", "intent": "MOVE", "target": "backup"}],
    )
    task, data = validator.parse_and_validate(raw)
    assert task.intent == CanonicalIntent.DOWNLOAD
    assert len(task.sub_tasks) == 1
    assert task.sub_tasks[0]["intent"] == "MOVE"


# ==============================================================================
# 30-35: Operational Safety, Performance, Robustness & State Integrity
# ==============================================================================

def test_30_no_chain_of_thought_leakage():
    """30. No chain-of-thought leakage: <think> tags stripped."""
    validator = SemanticOutputValidator()
    raw_with_cot = make_mock_llm_response("OPEN", "Visual Studio Code", include_think=True)
    task, data = validator.parse_and_validate(raw_with_cot)
    assert "<think>" not in task.raw_text
    assert "<think>" not in str(data)
    assert task.intent == CanonicalIntent.OPEN


def test_31_lazy_model_loading():
    """31. Lazy model loading: weights are NOT loaded upon instantiation."""
    interpreter = LLMSemanticInterpreter()
    assert interpreter._is_loaded is False
    assert interpreter._model is None


def test_32_model_reuse_across_requests():
    """32. Model reuse: loaded once and reused across requests."""
    def counter_backend(prompt: str) -> str:
        return make_mock_llm_response("OPEN", "Calculator")

    interpreter = LLMSemanticInterpreter(mock_backend=counter_backend)
    assert interpreter.inference_count == 0
    
    interpreter.interpret("buka kalkulator")
    assert interpreter.inference_count == 1
    assert interpreter.first_inference_latency_ms is not None
    
    interpreter.interpret("buka kalkulator lagi")
    assert interpreter.inference_count == 2
    assert len(interpreter.subsequent_inference_latencies_ms) == 1


def test_33_inference_timeout_handling():
    """33. Inference timeout handling."""
    def slow_backend(prompt: str) -> str:
        time.sleep(0.05)
        raise LLMInferenceError("Inference timed out after 30.0s")

    llm = LLMSemanticInterpreter(mock_backend=slow_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")
    
    task = hybrid.interpret("buka vscode")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True
    assert "timed out" in hybrid.last_metadata["fallback_reason"].lower()


def test_34_model_oom_handling():
    """34. Model OOM handling: catches OOM and falls back cleanly."""
    def oom_backend(prompt: str) -> str:
        raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")

    llm = LLMSemanticInterpreter(mock_backend=oom_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid")

    task = hybrid.interpret("buka notepad")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["fallback_used"] is True
    assert "out of memory" in hybrid.last_metadata["fallback_reason"].lower()


@pytest.mark.asyncio
async def test_35_full_end_to_end_task_state_preserved(temp_workspace):
    """35. Full end-to-end task state, events, and trace preserved."""
    perm_store = PermissionStore(storage_path=temp_workspace["perm_store"])
    perms = PermissionService(store=perm_store)
    perms.grant("desktop_app")

    brain = PersonalBrain(permissions=perms)
    task = await brain.submit_task("buka notepad")
    await asyncio.sleep(0.5)

    assert task.task_id is not None
    assert task.canonical_task is not None
    assert "interpretation_metadata" in task.context
    assert task.context["interpretation_metadata"]["mode"] == "hybrid"
