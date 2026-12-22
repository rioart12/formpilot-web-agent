"""
Step 19 Test Suite: LLM Gateway, Memory Guard, Privacy Firewall, and 5-Stage Contract Validation.
"""

from unittest.mock import MagicMock, patch
import pytest

from agent.llm_gateway.gateway import GatewayContractValidator, LLMGateway
from agent.llm_gateway.models import (
    LLMPlanOutput,
    LLMRequest,
    LLMResponse,
    LLMRuntimeMode,
    LLMSubtaskSpec,
)
from agent.llm_gateway.privacy import PrivacyFirewall
from agent.llm_gateway.providers.local_transformers import LocalTransformersProvider
from agent.llm_gateway.providers.remote_http import RemoteHTTPProvider


def test_privacy_firewall_scrubs_secrets_and_paths():
    """Verifies that sensitive tokens, keys, and directories are scrubbed."""
    raw_prompt = (
        "Here is my sk-abcdef1234567890abcdef123456 and Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 "
        "and path C:\\Windows\\System32\\cmd.exe and C:\\Users\\Administrator\\.ssh\\id_rsa"
    )
    sanitized = PrivacyFirewall.sanitize_text(raw_prompt)
    assert "sk-" not in sanitized
    assert "Bearer" not in sanitized
    assert "[REDACTED_OPENAI_KEY]" in sanitized
    assert "[REDACTED_AUTH_BEARER]" in sanitized
    assert "[SYSTEM_DIRECTORY]" in sanitized
    assert "[CREDENTIAL_DIRECTORY]" in sanitized

    context = {
        "api_key": "secret123",
        "username": "tester",
        "notes": "Bearer my_super_secret_token_value_here",
    }
    clean_ctx = PrivacyFirewall.sanitize_context(context)
    assert "api_key" not in clean_ctx
    assert clean_ctx["username"] == "tester"
    assert "[REDACTED_AUTH_BEARER]" in clean_ctx["notes"]


def test_local_transformers_memory_guard_protection():
    """
    Verifies that LocalTransformersProvider refuses to load when available RAM is below 6.0 GB.
    Protects 8 GB RAM CPU development machines from OOM crashes.
    """
    provider = LocalTransformersProvider()
    # Mock psutil memory return with 2 GB available RAM (below 6.0 GB threshold)
    mock_mem = MagicMock()
    mock_mem.available = 2.0 * (1024 ** 3)
    mock_mem.total = 8.0 * (1024 ** 3)

    with patch("psutil.virtual_memory", return_value=mock_mem):
        mem_check = provider.check_memory_available()
        assert not mem_check["safe"]
        assert mem_check["available_gb"] == 2.0
        assert mem_check["required_gb"] == 6.0
        assert not provider.is_available()


@pytest.mark.asyncio
async def test_local_transformers_generate_plan_aborts_on_low_memory():
    """Verifies generate_plan returns LLM_LOCAL_UNAVAILABLE_MEMORY on low RAM."""
    provider = LocalTransformersProvider()
    provider.is_enabled = True

    mock_mem = MagicMock()
    mock_mem.available = 1.5 * (1024 ** 3)
    mock_mem.total = 8.0 * (1024 ** 3)

    with patch("psutil.virtual_memory", return_value=mock_mem):
        req = LLMRequest(user_prompt="buat laporan AI")
        resp = await provider.generate_plan(req)
        assert not resp.success
        assert "LLM_LOCAL_UNAVAILABLE_MEMORY" in resp.error


def test_gateway_contract_validation_pipeline_success():
    """Verifies that a well-structured valid plan passes all 5 stages."""
    valid_plan = LLMPlanOutput(
        user_goal="Open Chrome, search AI, download report",
        requested_actions=["launch", "navigate", "search", "download"],
        subtasks=[
            LLMSubtaskSpec(id=1, description="Open Chrome", capability="desktop_app", action="launch", target="chrome"),
            LLMSubtaskSpec(id=2, description="Navigate to Google", capability="browser", action="navigate", target="https://google.com", depends_on=[1]),
            LLMSubtaskSpec(id=3, description="Search for AI", capability="browser", action="search", target="AI", depends_on=[2]),
            LLMSubtaskSpec(id=4, description="Download PDF", capability="browser", action="download", target="pdf", depends_on=[3]),
        ],
    )
    result = GatewayContractValidator.validate(valid_plan)
    assert result.is_valid
    assert result.stage == "all_passed"


def test_gateway_contract_validation_rejects_forward_dependencies():
    """Verifies Stage 3 rejects forward or non-existent dependency IDs."""
    invalid_plan = LLMPlanOutput(
        user_goal="Invalid dependency plan",
        requested_actions=["navigate"],
        subtasks=[
            LLMSubtaskSpec(id=1, description="Step 1", capability="browser", action="navigate", target="https://example.com", depends_on=[2]),
            LLMSubtaskSpec(id=2, description="Step 2", capability="browser", action="search", target="test"),
        ],
    )
    result = GatewayContractValidator.validate(invalid_plan)
    assert not result.is_valid
    assert result.stage == "stage_3_dependencies"
    assert "references invalid or forward dependency" in result.error


def test_gateway_contract_validation_rejects_unsupported_capability():
    """Verifies Stage 4 rejects ungrounded capabilities."""
    invalid_plan = LLMPlanOutput(
        user_goal="Ungrounded capability",
        requested_actions=["hack"],
        subtasks=[
            LLMSubtaskSpec(id=1, description="Attack system", capability="unknown_cap", action="execute_command"),
        ],
    )
    result = GatewayContractValidator.validate(invalid_plan)
    assert not result.is_valid
    assert result.stage == "stage_4_grounding"
    assert "unknown capability" in result.error


def test_gateway_contract_validation_quarantines_sensitive_paths():
    """Verifies Stage 5 security rejects plans targeting Windows system directories."""
    insecure_plan = LLMPlanOutput(
        user_goal="Access system dir",
        requested_actions=["delete"],
        subtasks=[
            LLMSubtaskSpec(
                id=1,
                description="Delete system file",
                capability="filesystem",
                action="delete",
                target=r"C:\Windows\System32\drivers\etc\hosts",
            ),
        ],
    )
    result = GatewayContractValidator.validate(insecure_plan)
    assert not result.is_valid
    assert result.stage == "stage_5_security"
    assert "forbidden system" in result.error


@pytest.mark.asyncio
async def test_llm_gateway_disabled_mode():
    """Verifies gateway returns safe error response when mode is DISABLED."""
    gateway = LLMGateway(mode=LLMRuntimeMode.DISABLED)
    req = LLMRequest(user_prompt="Buka chrome")
    resp = await gateway.plan_task(req)
    assert not resp.success
    assert "DISABLED" in resp.error
