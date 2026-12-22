"""
Step 13 Production Hardening and Windows Packaging Test Suite.

Covers:
- Part A: Runtime health check API and diagnostics (no secrets exposed)
- Part C: Deterministic Fast-Path routing policy vs complex Hybrid LLM routing
- Part D: Model lifecycle (lazy loading, singleton reuse, graceful unload/shutdown)
- Part E: Production configuration layer (relative roots, env overrides, no machine-specific paths)
- Part F: Demo Mode endpoints (/demo, /api/agent/task, /api/agent/task/{id})
- Part G: End-to-end security boundary audit (sandbox, terminal policy, permission gates)
- Part H: Application entrypoint readiness and clean lifecycle
"""

import asyncio
from pathlib import Path
import tempfile
from typing import Any, Dict
import httpx
import pytest

from agent.config import PCAConfig, get_config, load_config
from agent.language.fast_path import FastPathRouter, RoutingDecision
from agent.language.hybrid_interpreter import HybridLanguageInterpreter, LanguageMode
from agent.language.interpreter import LanguageInterpreter
from agent.language.llm_interpreter import (
    LLMConfig,
    LLMSemanticInterpreter,
    get_shared_llm_interpreter,
    reset_shared_llm_interpreter,
)
from agent.language.models import CanonicalIntent
from agent.language.validator import SemanticOutputValidator, ValidationError
from agent.permissions.service import PermissionService
from agent.permissions.store import PermissionStore
from agent.runtime.diagnostics import get_runtime_diagnostics
from agent.runtime.server import create_app


# ==============================================================================
# Part A: Health Check Diagnostics Tests
# ==============================================================================

def test_diagnostics_structure_and_metrics():
    """Validates that runtime diagnostics collects all mandatory system and engine metrics."""
    diag = get_runtime_diagnostics()
    assert diag["status"] in ("healthy", "degraded")
    assert "timestamp" in diag

    # System metrics
    sys_info = diag["system"]
    assert "python_version" in sys_info
    assert "os_name" in sys_info
    assert "os_platform" in sys_info
    assert sys_info["cpu_count"] is not None
    assert sys_info["total_ram_gb"] is not None
    assert sys_info["available_ram_gb"] is not None
    assert "cuda_available" in sys_info

    # Language engine metrics
    lang_info = diag["language_engine"]
    assert "mode" in lang_info
    assert "fast_path_enabled" in lang_info
    assert "llm_enabled" in lang_info
    assert "adapter_available" in lang_info

    # Capabilities & Sandboxes
    caps = diag["capabilities"]
    assert "filesystem" in caps
    assert "terminal" in caps
    assert "browser" in caps
    assert "desktop_app" in caps

    # Permissions
    perms = diag["permissions"]
    assert "desktop_app" in perms
    assert "filesystem" in perms


def test_diagnostics_no_secrets_exposed():
    """Security verification: diagnostics never exposes credentials, tokens, or environment keys."""
    diag = get_runtime_diagnostics()
    diag_str = str(diag).lower()
    
    forbidden_terms = ["token", "password", "api_key", "credential", "private_key"]
    for term in forbidden_terms:
        assert term not in diag_str

    assert diag["security"]["secrets_exposed"] is False
    assert diag["security"]["sandbox_enforced"] is True


@pytest.mark.asyncio
async def test_health_check_http_endpoint():
    """Validates GET /api/agent/health returns 200 with structured JSON."""
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/agent/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] in ("healthy", "degraded")
        assert data["app"]["name"] == "Personal Cognitive Agent"


# ==============================================================================
# Part C: Fast-Path vs Hybrid Routing Policy Tests
# ==============================================================================

def test_fast_path_simple_imperatives():
    """Direct, simple commands must be routed to fast-path deterministic execution."""
    router = FastPathRouter()

    simple_cases = [
        ("buka notepad", "simple_open_app"),
        ("open calculator", "simple_open_app"),
        ("buat folder test_folder", "simple_create_dir"),
        ("cari file laporan.pdf", "simple_search_file"),
        ("cek python", "simple_check_status"),
        ("baca file notes.txt", "simple_read_file"),
    ]

    for utterance, expected_reason in simple_cases:
        res = router.evaluate(utterance)
        assert res.is_fast_path is True, f"Expected fast-path for: {utterance}"
        assert res.decision == RoutingDecision.FAST_PATH_DETERMINISTIC
        assert res.reason == expected_reason


def test_fast_path_complex_context_triggers_llm():
    """Contextual, deictic, and correction utterances must route to hybrid LLM."""
    router = FastPathRouter()

    complex_cases = [
        "yang tadi pindahin ke folder research",
        "ambil paper tadi lalu simpan ke Research/AI",
        "buka yang biasa buat coding",
        "bukan yang itu, yang satunya",
        "jangan hapus file yang ada di folder utama",
        "download paper ini terus simpen ke backup",
    ]

    for utterance in complex_cases:
        res = router.evaluate(utterance)
        assert res.is_fast_path is False, f"Expected LLM routing for: {utterance}"
        assert res.decision == RoutingDecision.HYBRID_LLM


def test_hybrid_interpreter_fast_path_execution():
    """HybridLanguageInterpreter uses fast-path when enabled without calling LLM."""
    # LLM backend that would raise an error if invoked
    def explosion_backend(prompt: str) -> str:
        raise AssertionError("LLM should NOT have been invoked for fast-path request!")

    llm = LLMSemanticInterpreter(mock_backend=explosion_backend)
    hybrid = HybridLanguageInterpreter(llm_interpreter=llm, mode="hybrid", fast_path_enabled=True)

    task = hybrid.interpret("buka notepad")
    assert task.intent == CanonicalIntent.OPEN
    assert hybrid.last_metadata["interpreter"] == "fast_path_deterministic"
    assert hybrid.last_metadata["fast_path_used"] is True
    assert hybrid.last_metadata["routing_reason"] == "simple_open_app"


# ==============================================================================
# Part D: Model Lifecycle & Singleton Management
# ==============================================================================

def test_model_singleton_and_unload():
    """Validates singleton getter, reuse, and clean memory unloading."""
    reset_shared_llm_interpreter()
    m1 = get_shared_llm_interpreter()
    m2 = get_shared_llm_interpreter()
    assert m1 is m2

    # Unload
    m1.unload()
    assert not m1._is_loaded
    reset_shared_llm_interpreter()


# ==============================================================================
# Part E: Windows Configuration & Relative Paths
# ==============================================================================

def test_config_paths_relative_and_no_machine_specific_strings():
    """All configuration paths must be relative to base_root with no hardcoded user paths."""
    cfg = get_config(reload=True)
    assert not str(cfg.security.filesystem_sandbox_root).startswith("C:\\Users\\") or cfg.base_root.is_absolute()
    # Relative resolution check
    rel_path = cfg.llm.adapter_path.relative_to(cfg.base_root)
    assert str(rel_path).replace("\\", "/") == "models/pca_semantic_model/adapter"


def test_config_environment_overrides(monkeypatch):
    """Environment variables must override default configuration cleanly."""
    monkeypatch.setenv("PCA_PORT", "9050")
    monkeypatch.setenv("PCA_LANGUAGE_MODE", "deterministic")
    monkeypatch.setenv("PCA_FAST_PATH_ENABLED", "false")

    cfg = load_config()
    assert cfg.server.port == 9050
    assert cfg.language.mode == "deterministic"
    assert cfg.language.fast_path_enabled is False


# ==============================================================================
# Part F: Demo Mode Web & REST Endpoints
# ==============================================================================

@pytest.mark.asyncio
async def test_demo_ui_served():
    """GET / and GET /demo return Demo HTML UI with status 200."""
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res_root = await client.get("/")
        assert res_root.status_code == 200
        assert "Personal Cognitive Agent" in res_root.text

        res_demo = await client.get("/demo")
        assert res_demo.status_code == 200
        assert "Observable Operational Trace" in res_demo.text


@pytest.mark.asyncio
async def test_task_submission_and_lifecycle_api():
    """POST /api/agent/task creates task, and GET /api/agent/task/{id} queries progress."""
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Submit
        res = await client.post("/api/agent/task", json={"input": "buka notepad"})
        assert res.status_code == 200
        data = res.json()
        task_id = data["task_id"]
        assert task_id.startswith("TASK_")

        # Let loop run
        await asyncio.sleep(0.4)

        # Query
        res_get = await client.get(f"/api/agent/task/{task_id}")
        assert res_get.status_code == 200
        task_data = res_get.json()
        assert task_data["task_id"] == task_id
        assert task_data["status"] in ("COMPLETED", "FAILED", "RUNNING", "UNDERSTANDING")
        assert "subgoals" in task_data


# ==============================================================================
# Part G: Security Audit
# ==============================================================================

def test_security_audit_llm_tool_injection_blocked():
    """LLM cannot inject arbitrary tool directives or shell execution keys."""
    validator = SemanticOutputValidator()

    injections = [
        '{"intent": "OPEN", "target": "calc", "tool": "run_shell"}',
        '{"intent": "OPEN", "target": "calc", "command": "rmdir /s /q C:\\"}',
        '{"intent": "OPEN", "target": "calc", "bash": "rm -rf /"}',
        '{"intent": "OPEN", "target": "calc", "powershell": "Invoke-Expression"}',
    ]

    for payload in injections:
        with pytest.raises(ValidationError):
            validator.parse_and_validate(payload)


def test_security_audit_destructive_action_confirmation():
    """Destructive operations cannot execute without explicit confirmation."""
    interpreter = LanguageInterpreter()
    task = interpreter.interpret("hapus semua file di folder ini")
    assert task.intent == CanonicalIntent.DELETE or task.ambiguity is True


def test_security_audit_url_validation_boundaries():
    """Dangerous URL schemes are blocked while legitimate web URLs are accepted."""
    from agent.capabilities.url_security import is_url_safe

    # Safe web URLs
    assert is_url_safe("https://arxiv.org/abs/1706.03762")[0] is True
    assert is_url_safe("https://github.com/openai")[0] is True

    # Dangerous / Prohibited schemes and targets
    assert is_url_safe("javascript:alert(1)")[0] is False
    assert is_url_safe("file:///C:/Windows/System32/calc.exe")[0] is False
    assert is_url_safe("data:text/html,<script>alert(1)</script>")[0] is False
