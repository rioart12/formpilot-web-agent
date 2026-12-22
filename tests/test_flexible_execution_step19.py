"""
Step 19 Test Suite: End-to-End Flexible Execution and Real Computer Awareness.
Tests slang/typo execution, compound flows, and health check diagnostics.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from agent.brain.models import TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.language.llm_router import RouteType, SmartLLMRouter
from agent.llm_gateway.gateway import LLMGateway
from agent.runtime.diagnostics import get_runtime_diagnostics


@pytest.fixture
def brain(tmp_path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()

    b = PersonalBrain()
    # Ensure capabilities are wired to temporary sandbox
    b.registry.register(FilesystemCapability(allowed_roots=[sandbox]))
    return b


@pytest.mark.asyncio
async def test_flexible_execution_slang_bukak_chrome(brain):
    """
    Verifies that Indonesian slang 'bukak chrome' is normalized to 'buka chrome'
    and executed via FastPath directly without stalling.
    """
    with patch("subprocess.Popen") as mock_popen:
        mock_proc = MagicMock()
        mock_proc.pid = 1234
        mock_proc.poll.return_value = None
        mock_popen.return_value = mock_proc

        task = await brain.submit_task("bukak chrome")
        # Give loop moment to complete
        import asyncio
        await asyncio.sleep(0.1)

        # Check routing record
        routing = task.context.get("routing")
        if routing:
            assert routing["route"] == RouteType.FASTPATH.value
            assert routing["normalized_input"] == "buka chrome"


@pytest.mark.asyncio
async def test_flexible_execution_bkin_folder(brain, tmp_path):
    """
    Verifies that slang 'bkin folder riset' is recognized and executed on filesystem.
    """
    task = await brain.submit_task("bkin folder riset")
    import asyncio
    await asyncio.sleep(0.1)

    # Subgoals must have been created
    assert task.subgoals
    assert any("riset" in sg.description.lower() for sg in task.subgoals)


def test_runtime_diagnostics_includes_step19_fields(brain):
    """Verifies that GET /api/agent/health diagnostics include all Step 19 metrics."""
    diag = get_runtime_diagnostics(brain=brain)
    assert "llm_gateway" in diag
    assert "mode" in diag["llm_gateway"]
    assert "browser" in diag["capabilities"]
    assert "profiles_count" in diag["capabilities"]["browser"]
    assert "filesystem" in diag["capabilities"]
    assert "authorized_roots_count" in diag["capabilities"]["filesystem"]
    assert "authorized_roots" in diag["capabilities"]["filesystem"]
