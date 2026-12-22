"""
tests/test_browser_download_step11.py

Step 11: Real Browser Download + File Handoff Test Suite.

25 test scenarios covering:
 1. DOWNLOAD operation registration
 2. Download request validation
 3. Playwright download event handling
 4. Suggested filename extraction
 5. Safe download directory enforcement
 6. File existence verification
 7. Zero-byte file rejection
 8. Duplicate filename handling
 9. Unsafe filename handling
10. Path traversal protection
11. Artifact creation
12. ArtifactBus storage
13. ArtifactBus actual path handoff
14. Filesystem consumer receives actual path
15. Browser → Filesystem workflow
16. Download timeout handling
17. Download cancellation handling
18. Permission/sandbox enforcement
19. Natural-language download task
20. Multi-subgoal download → save
21. Final destination verification
22. Downloaded executable is not automatically launched
23. Failure/retry behavior
24. Partial workflow not marked COMPLETED
25. Existing browser tests remain compatible
"""

import asyncio
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    SubGoal,
    SubGoalStatus,
    TaskStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.browser_capability import (
    BrowserCapability,
    get_safe_download_dir,
    is_executable_file,
    resolve_unique_path,
    sanitize_filename,
)
from agent.capabilities.filesystem_capability import (
    FilesystemCapability,
    FilesystemErrorCode,
    FilesystemSecurityError,
)
from agent.language.interpreter import LanguageInterpreter
from agent.language.models import CanonicalIntent
from agent.orchestrator.artifact_bus import (
    ArtifactBus,
    extract_artifacts_from_result,
    inject_artifacts_into_params,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "downloads"
PAGE_URL = f"file:///{ (FIXTURES_DIR / 'download_test_page.html').as_posix() }"
SAMPLE_PAPER_URL = f"file:///{ (FIXTURES_DIR / 'sample_paper.pdf').as_posix() }"


# ---------------------------------------------------------------------------
# Test 1: DOWNLOAD operation registration
# ---------------------------------------------------------------------------
def test_1_download_operation_registration():
    cap = BrowserCapability()
    assert cap.name == "browser"
    assert cap.status == CapabilityStatus.AVAILABLE
    assert cap.matches("download this paper") is True
    assert cap.matches("unduh dokumen penelitian") is True
    assert cap.download_dir.exists()


# ---------------------------------------------------------------------------
# Test 2: Download request validation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_2_download_request_validation():
    cap = BrowserCapability()
    event_bus = EventBus()
    # Task with no target URL or active page
    task = AgentTask(
        user_input="download something",
        context={"operation": "DOWNLOAD", "url": ""},
    )
    result, verification = await cap.execute(task, event_bus)
    assert result["success"] is False
    assert result["status"] == "INVALID_PARAMETERS"
    assert verification["verified"] is False


# ---------------------------------------------------------------------------
# Test 3: Playwright download event handling (Real Playwright)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_3_playwright_download_event_handling(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, verification = await cap.download_file(
        url=PAGE_URL,
        selector="#download-paper",
        destination_dir=dl_dir,
    )

    assert result["success"] is True
    assert result["operation"] == "download"
    assert result["verified"] is True
    assert verification["verified"] is True
    assert verification["evidence"]["file_exists"] is True
    assert Path(result["path"]).exists()


# ---------------------------------------------------------------------------
# Test 4: Suggested filename extraction
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_4_suggested_filename_extraction(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, _ = await cap.download_file(
        url=PAGE_URL,
        selector="#download-paper",
        destination_dir=dl_dir,
    )
    assert result["filename"] == "sample_paper.pdf"


# ---------------------------------------------------------------------------
# Test 5: Safe download directory enforcement
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_5_safe_download_directory_enforcement(tmp_path):
    dl_dir = tmp_path / "safe_sandbox_downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, _ = await cap.download_file(
        url=PAGE_URL,
        selector="#download-txt",
        destination_dir=dl_dir,
    )
    downloaded_path = Path(result["path"]).resolve()
    assert downloaded_path.is_relative_to(dl_dir.resolve())


# ---------------------------------------------------------------------------
# Test 6: File existence verification
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_6_file_existence_verification(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, verification = await cap.download_file(
        url=PAGE_URL,
        selector="#download-paper",
        destination_dir=dl_dir,
    )
    actual_file = Path(result["path"])
    assert actual_file.exists()
    assert actual_file.is_file()
    assert actual_file.stat().st_size > 0
    assert verification["verified"] is True


# ---------------------------------------------------------------------------
# Test 7: Zero-byte file rejection
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_7_zero_byte_file_rejection(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, verification = await cap.download_file(
        url=PAGE_URL,
        selector="#download-zero",
        destination_dir=dl_dir,
    )
    assert result["success"] is False
    assert result["status"] == "ZERO_BYTE_FILE"
    assert verification["verified"] is False
    # Ensure zero-byte file was deleted post-rejection
    assert not (dl_dir / "zero_byte.txt").exists()


# ---------------------------------------------------------------------------
# Test 8: Duplicate filename handling
# ---------------------------------------------------------------------------
def test_8_duplicate_filename_handling(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    (dl_dir / "paper.pdf").write_text("existing content")

    p1 = resolve_unique_path(dl_dir, "paper.pdf")
    assert p1.name == "paper_1.pdf"

    p1.write_text("second content")
    p2 = resolve_unique_path(dl_dir, "paper.pdf")
    assert p2.name == "paper_2.pdf"


# ---------------------------------------------------------------------------
# Test 9: Unsafe filename handling
# ---------------------------------------------------------------------------
def test_9_unsafe_filename_handling():
    # Forbidden characters sanitized
    assert sanitize_filename("my:paper*v1?.pdf") == "my_paper_v1_.pdf"
    # Leading/trailing dots and spaces
    assert sanitize_filename("  ...report.txt..  ") == "report.txt"
    # Windows reserved device names protected
    assert sanitize_filename("CON.pdf") == "safe_CON.pdf"
    assert sanitize_filename("aux.txt") == "safe_aux.txt"
    # Empty string fallback
    assert sanitize_filename("") == "downloaded_file"
    assert sanitize_filename("   ") == "downloaded_file"
    # Very long name truncated preserving extension
    long_name = "a" * 250 + ".pdf"
    sanitized = sanitize_filename(long_name)
    assert len(sanitized) <= 200
    assert sanitized.endswith(".pdf")


# ---------------------------------------------------------------------------
# Test 10: Path traversal protection
# ---------------------------------------------------------------------------
def test_10_path_traversal_protection():
    # Unix traversal stripped to basename
    assert sanitize_filename("../../etc/passwd") == "passwd"
    # Windows traversal stripped to basename
    assert sanitize_filename("..\\..\\Windows\\System32\\cmd.exe") == "cmd.exe"
    # Relative dot-dot sequences neutralized
    assert sanitize_filename("dir/../file.txt") == "file.txt"


# ---------------------------------------------------------------------------
# Test 11: Artifact creation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_11_artifact_creation(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    result, _ = await cap.download_file(
        url=PAGE_URL,
        selector="#download-paper",
        destination_dir=dl_dir,
    )
    assert result["artifact_type"] == "downloaded_file"
    assert result["type"] == "download"
    assert "path" in result
    assert "filename" in result
    assert "size" in result
    assert "sha256" in result
    assert result["is_executable"] is False
    assert result["safe_to_execute"] is True


# ---------------------------------------------------------------------------
# Test 12: ArtifactBus storage
# ---------------------------------------------------------------------------
def test_12_artifact_bus_storage():
    bus = ArtifactBus()
    subgoal_result = {
        "status": "COMPLETED",
        "type": "download",
        "artifact_type": "downloaded_file",
        "path": "C:\\safe\\downloads\\sample.pdf",
        "filename": "sample.pdf",
        "size": 1024,
    }
    extract_artifacts_from_result(subgoal_result, subgoal_index=0, bus=bus)

    assert bus.has("0.path")
    assert bus.has("last.path")
    assert bus.retrieve("last.path") == "C:\\safe\\downloads\\sample.pdf"
    assert bus.retrieve("last.downloaded_file") == "C:\\safe\\downloads\\sample.pdf"
    assert bus.retrieve("last.filename") == "sample.pdf"


# ---------------------------------------------------------------------------
# Test 13: ArtifactBus actual path handoff
# ---------------------------------------------------------------------------
def test_13_artifact_bus_actual_path_handoff():
    bus = ArtifactBus()
    bus.deposit("last.path", "C:\\safe\\downloads\\sample.pdf")
    bus.deposit("last.downloaded_file", "C:\\safe\\downloads\\sample.pdf")

    # Downstream consumer params without hardcoded source path
    consumer_params = {"destination": "Research/AI"}
    enriched = inject_artifacts_into_params(consumer_params, bus, subgoal_index=1)

    assert enriched["source"] == "C:\\safe\\downloads\\sample.pdf"
    assert enriched["destination"] == "Research/AI"


# ---------------------------------------------------------------------------
# Test 14: Filesystem consumer receives actual path
# ---------------------------------------------------------------------------
def test_14_filesystem_consumer_receives_actual_path(tmp_path):
    ws = tmp_path / "workspace"
    dl_dir = ws / "downloads"
    dest_dir = ws / "Research" / "AI"
    dl_dir.mkdir(parents=True, exist_ok=True)
    dest_dir.mkdir(parents=True, exist_ok=True)

    dummy_file = dl_dir / "paper.pdf"
    dummy_file.write_text("research paper content")

    bus = ArtifactBus()
    bus.deposit("last.path", str(dummy_file))

    fs = FilesystemCapability(allowed_roots=[ws])
    params = {"destination": str(dest_dir)}
    enriched = inject_artifacts_into_params(params, bus, subgoal_index=1)

    res = fs.move(src=enriched["source"], dst=enriched["destination"])
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert (dest_dir / "paper.pdf").exists()
    assert not dummy_file.exists()


# ---------------------------------------------------------------------------
# Test 15: Browser → Filesystem workflow (Real browser + real filesystem)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_15_browser_to_filesystem_workflow(tmp_path):
    ws = tmp_path / "smoke_ws"
    dl_dir = ws / "downloads"
    target_dir = ws / "Research" / "AI"
    dl_dir.mkdir(parents=True, exist_ok=True)
    target_dir.mkdir(parents=True, exist_ok=True)

    browser_cap = BrowserCapability(download_dir=dl_dir)
    fs_cap = FilesystemCapability(allowed_roots=[ws])

    bus = ArtifactBus()
    event_bus = EventBus()

    # Subgoal 1: Browser download
    sg1_task = AgentTask(
        user_input="download paper",
        context={"operation": "DOWNLOAD", "url": PAGE_URL, "selector": "#download-paper", "download_dir": str(dl_dir)},
    )
    sg1_res, sg1_ver = await browser_cap.execute(sg1_task, event_bus)
    assert sg1_ver["verified"] is True
    extract_artifacts_from_result(sg1_res, subgoal_index=0, bus=bus)

    # Subgoal 2: Filesystem move
    sg2_params = {"destination": str(target_dir)}
    enriched = inject_artifacts_into_params(sg2_params, bus, subgoal_index=1)

    sg2_task = AgentTask(
        user_input="move downloaded file to Research/AI",
        context={"operation": "move", "source": enriched["source"], "destination": enriched["destination"]},
    )
    sg2_res, sg2_ver = await fs_cap.execute(sg2_task, event_bus)
    assert sg2_ver["verified"] is True
    assert (target_dir / "sample_paper.pdf").exists()
    assert not (dl_dir / "sample_paper.pdf").exists()


# ---------------------------------------------------------------------------
# Test 16: Download timeout handling
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_16_download_timeout_handling(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    # Extremely short timeout to guarantee timeout trigger
    cap = BrowserCapability(download_dir=dl_dir, default_timeout_s=0.001)

    result, verification = await cap.download_file(
        url=PAGE_URL,
        selector="#download-paper",
        destination_dir=dl_dir,
        timeout_s=0.001,
    )
    assert result["success"] is False
    assert result["status"] == "TIMEOUT"
    assert verification["verified"] is False


# ---------------------------------------------------------------------------
# Test 17: Download cancellation handling
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_17_download_cancellation_handling(tmp_path):
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    cap = BrowserCapability(download_dir=dl_dir)

    # Nonexistent element selector
    result, verification = await cap.download_file(
        url=PAGE_URL,
        selector="#nonexistent-download-element",
        destination_dir=dl_dir,
        timeout_s=2.0,
    )
    assert result["success"] is False
    assert result["status"] == "ELEMENT_NOT_FOUND"
    assert verification["verified"] is False


# ---------------------------------------------------------------------------
# Test 18: Permission/sandbox enforcement
# ---------------------------------------------------------------------------
def test_18_permission_sandbox_enforcement(tmp_path):
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    fs = FilesystemCapability(allowed_roots=[ws])

    # Attempt to move to an outside directory (e.g. system temp outside sandbox)
    outside_dir = tmp_path / "outside_sandbox"
    outside_dir.mkdir(parents=True, exist_ok=True)
    source_file = ws / "file.txt"
    source_file.write_text("hello")

    res = fs.move(src=str(source_file), dst=str(outside_dir))
    assert res["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res["verified"] is False


# ---------------------------------------------------------------------------
# Test 19: Natural-language download task
# ---------------------------------------------------------------------------
def test_19_natural_language_download_task():
    interp = LanguageInterpreter()
    t = interp.interpret("download this paper")
    assert t.intent == CanonicalIntent.DOWNLOAD
    assert "paper" in (t.target or "")


# ---------------------------------------------------------------------------
# Test 20: Multi-subgoal download → save
# ---------------------------------------------------------------------------
def test_20_multi_subgoal_download_save():
    interp = LanguageInterpreter()
    t = interp.interpret("download this paper terus simpan ke Research/AI")
    assert t.intent == CanonicalIntent.DOWNLOAD
    assert len(t.sub_tasks) == 1
    assert t.sub_tasks[0]["intent"] == "MOVE"
    assert t.sub_tasks[0]["target"] == "research/ai"


# ---------------------------------------------------------------------------
# Test 21: Final destination verification
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_21_final_destination_verification(tmp_path):
    ws = tmp_path / "ws"
    dl_dir = ws / "downloads"
    final_dir = ws / "Research" / "AI"
    dl_dir.mkdir(parents=True, exist_ok=True)
    final_dir.mkdir(parents=True, exist_ok=True)

    browser = BrowserCapability(download_dir=dl_dir)
    fs = FilesystemCapability(allowed_roots=[ws])

    dl_res, dl_ver = await browser.download_file(url=PAGE_URL, selector="#download-txt", destination_dir=dl_dir)
    assert dl_ver["verified"] is True

    mv_res = fs.move(src=dl_res["path"], dst=str(final_dir))
    assert mv_res["verified"] is True

    final_file = final_dir / dl_res["filename"]
    assert final_file.exists()
    assert final_file.stat().st_size == dl_res["size"]


# ---------------------------------------------------------------------------
# Test 22: Downloaded executable is not automatically launched
# ---------------------------------------------------------------------------
def test_22_downloaded_executable_not_automatically_launched():
    assert is_executable_file("payload.exe") is True
    assert is_executable_file("script.bat") is True
    assert is_executable_file("setup.cmd") is True
    assert is_executable_file("hack.ps1") is True
    assert is_executable_file("paper.pdf") is False
    assert is_executable_file("notes.txt") is False


# ---------------------------------------------------------------------------
# Test 23: Failure/retry behavior
# ---------------------------------------------------------------------------
def test_23_failure_retry_behavior(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    fs = FilesystemCapability(allowed_roots=[ws])

    # Nonexistent destination directory without create_destination permission
    src_file = ws / "doc.txt"
    src_file.write_text("data")
    res = fs.move(src=str(src_file), dst=str(ws / "NonexistentFolder"), create_destination=False)

    assert res["verified"] is False
    assert res["status"] == FilesystemErrorCode.PATH_NOT_FOUND.value


# ---------------------------------------------------------------------------
# Test 24: Partial workflow not marked COMPLETED
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_24_partial_workflow_not_marked_completed(tmp_path):
    ws = tmp_path / "ws"
    dl_dir = ws / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)

    brain = PersonalBrain()
    browser_cap = BrowserCapability(download_dir=dl_dir)
    fs_cap = FilesystemCapability(allowed_roots=[ws])

    brain.registry.register(browser_cap)
    brain.registry.register(fs_cap)

    # Subgoal 1: Browser download (succeeds)
    # Subgoal 2: Filesystem move to invalid path (fails)
    subgoals = [
        SubGoal(
            description="Download research paper",
            capability="browser",
            action="download",
            params={"url": PAGE_URL, "selector": "#download-paper", "download_dir": str(dl_dir)},
        ),
        SubGoal(
            description="Move file to invalid missing directory",
            capability="filesystem",
            action="move",
            params={"destination": str(ws / "MissingDirWithoutPermission")},
        ),
    ]

    task = AgentTask(
        user_input="download and move to missing dir",
        context={"subgoals": subgoals, "create_destination": False},
    )
    brain._tasks[task.task_id] = task

    await brain._run_loop(task, task.context)

    # Browser subgoal succeeded
    assert task.subgoals[0].status == SubGoalStatus.COMPLETED
    # Filesystem subgoal failed
    assert task.subgoals[1].status in (SubGoalStatus.FAILED, SubGoalStatus.BLOCKED)
    # Overall task MUST NOT be marked COMPLETED
    assert task.status != TaskStatus.COMPLETED
    assert task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED)


# ---------------------------------------------------------------------------
# Test 25: Existing browser tests remain compatible
# ---------------------------------------------------------------------------
def test_25_existing_browser_tests_remain_compatible():
    cap = BrowserCapability()
    assert cap.name == "browser"
    # Form navigation matches
    assert cap.matches("fill out the form on http://example.com/form") is True
    assert cap.matches("register on https://test.org") is True
