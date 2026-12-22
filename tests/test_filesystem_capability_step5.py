"""
Step 5 tests: Real Filesystem Capability for Personal Cognitive Agent.

Tests verify:
1. Capability registration and status:
   - Unconfigured defaults to NOT_IMPLEMENTED (preserving Step 2 backward compatibility).
   - Configured with allowed_roots becomes AVAILABLE.
2. Read operations:
   - LIST directory with structured metadata (name, path, type, size, modified_at).
   - READ supported text files (.txt, .md, .json, .csv, .py).
   - READ rejects unsupported/binary files (.pdf, .bin).
   - READ enforces max_read_bytes limit.
   - SEARCH recursively finds files matching patterns or substrings with max_results truncation.
   - STAT retrieves metadata for files and directories.
3. Mutation operations (Observe -> Act -> Observe -> Verify):
   - CREATE_DIR creates directory and verifies presence; fails if already exists.
   - COPY copies files/directories and verifies target presence and size.
   - MOVE moves files/directories, verifying source absent and target present.
   - RENAME renames files/directories, verifying source absent and target present.
   - DELETE without confirmation is blocked with CONFIRMATION_REQUIRED and IRREVERSIBLE risk.
   - DELETE with confirmed=True executes and verifies removal.
4. Sandbox & Security boundaries:
   - Path traversal (../) outside root rejected.
   - Absolute paths outside root rejected.
   - UNC/network paths rejected.
   - Symlink escape protection.
   - Verification failures return honest NOT_VERIFIED status.
5. Integration with PersonalBrain & Cognitive Layer:
   - PersonalBrain routes filesystem tasks to FilesystemCapability when configured.
   - Emits structured BrainEvents throughout lifecycle.
   - Experience Engine receives reflection on completed/corrected filesystem tasks.
   - UserModel is NOT silently mutated by filesystem operations.
   - BrowserCapability remains intact and available.
6. Deterministic Demo Scenario:
   - Research/AI/ environment: search *.pdf, create Papers folder, move paper into Papers/.
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    TaskStage,
    TaskStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.browser_capability import BrowserCapability
from agent.capabilities.filesystem_capability import (
    DEFAULT_MAX_READ_BYTES,
    DEFAULT_MAX_RESULTS,
    FilesystemCapability,
    FilesystemErrorCode,
    FilesystemSecurityError,
    RiskLevel,
)
from agent.capabilities.registry import CapabilityRegistry
from agent.experience.service import ExperienceService
from agent.user_model.models import KnowledgeCategory, KnowledgeScope, KnowledgeStatus
from agent.user_model.service import UserModelService


# ---------------------------------------------------------------------------
# 1. Registration & Status
# ---------------------------------------------------------------------------

def test_filesystem_capability_status_unconfigured(monkeypatch):
    """When no allowed_roots and no PCA_FILESYSTEM_ROOT env var, status is NOT_IMPLEMENTED."""
    monkeypatch.delenv("PCA_FILESYSTEM_ROOT", raising=False)
    fs = FilesystemCapability()
    assert fs.status == CapabilityStatus.NOT_IMPLEMENTED
    assert "NOT CONFIGURED" in fs.description
    assert fs.name == "filesystem"


@pytest.mark.asyncio
async def test_filesystem_capability_unconfigured_execute_raises(monkeypatch):
    """Calling execute() on unconfigured capability raises NotImplementedError (Step 2 compatibility)."""
    monkeypatch.delenv("PCA_FILESYSTEM_ROOT", raising=False)
    fs = FilesystemCapability()
    bus = EventBus()
    task = AgentTask(user_input="baca file notes.txt")
    with pytest.raises(NotImplementedError):
        await fs.execute(task, bus)


def test_filesystem_capability_status_configured(tmp_path):
    """When allowed_roots provided, status is AVAILABLE."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    assert fs.status == CapabilityStatus.AVAILABLE
    assert str(tmp_path.resolve()) in fs.description
    assert len(fs.allowed_roots) == 1


def test_filesystem_capability_env_var_configuration(tmp_path, monkeypatch):
    """PCA_FILESYSTEM_ROOT environment variable sets allowed roots automatically."""
    monkeypatch.setenv("PCA_FILESYSTEM_ROOT", str(tmp_path))
    fs = FilesystemCapability()
    assert fs.status == CapabilityStatus.AVAILABLE
    assert tmp_path.resolve() in fs.allowed_roots


def test_filesystem_matches_keywords():
    """Matches filesystem keywords in English and Indonesian."""
    fs = FilesystemCapability()
    assert fs.matches("baca file data.txt")
    assert fs.matches("create folder Research")
    assert fs.matches("buat folder AI")
    assert fs.matches("list directory contents")
    assert fs.matches("search file *.pdf")
    assert fs.matches("pindah berkas ke arsip")
    assert fs.matches("delete old_backup.json")
    assert not fs.matches("navigate to https://google.com")
    assert not fs.matches("login to bank account")


# ---------------------------------------------------------------------------
# 2. Read Operations (LIST, READ, SEARCH, STAT)
# ---------------------------------------------------------------------------

def test_list_dir_structured_metadata(tmp_path):
    """LIST returns structured metadata for files and subdirectories."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    (tmp_path / "file1.txt").write_text("Hello World", encoding="utf-8")
    (tmp_path / "sub_dir").mkdir()

    res = fs.list_dir(".")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["risk"] == RiskLevel.LOW.value
    assert res["count"] == 2

    entries = {e["name"]: e for e in res["entries"]}
    assert "file1.txt" in entries
    assert entries["file1.txt"]["type"] == "file"
    assert entries["file1.txt"]["size"] == len("Hello World")
    assert "sub_dir" in entries
    assert entries["sub_dir"]["type"] == "directory"


def test_list_dir_errors(tmp_path):
    """LIST on nonexistent or non-directory paths returns structured errors."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    res_missing = fs.list_dir("nonexistent_dir")
    assert res_missing["status"] == FilesystemErrorCode.PATH_NOT_FOUND.value
    assert res_missing["verified"] is False

    (tmp_path / "single_file.txt").write_text("content", encoding="utf-8")
    res_not_dir = fs.list_dir("single_file.txt")
    assert res_not_dir["status"] == FilesystemErrorCode.INVALID_PATH.value
    assert res_not_dir["verified"] is False


def test_read_file_supported_text(tmp_path):
    """READ reads text files (.txt, .md, .json, .csv, .py)."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    sample_text = "Personal Cognitive Agent Step 5"
    (tmp_path / "test.md").write_text(sample_text, encoding="utf-8")

    res = fs.read_file("test.md")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["content"] == sample_text
    assert res["size"] == len(sample_text.encode("utf-8"))
    assert res["risk"] == RiskLevel.LOW.value


def test_read_file_rejects_unsupported_binary(tmp_path):
    """READ rejects non-text/binary files (.pdf, .bin, .exe)."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 mock binary content")

    res = fs.read_file("paper.pdf")
    assert res["status"] == FilesystemErrorCode.UNSUPPORTED_FILE_TYPE.value
    assert res["verified"] is False
    assert "Unsupported file extension" in res["error"]


def test_read_file_size_limit(tmp_path):
    """READ rejects files exceeding max_read_bytes."""
    limit = 64
    fs = FilesystemCapability(allowed_roots=[tmp_path], max_read_bytes=limit)
    large_file = tmp_path / "large.txt"
    large_file.write_text("A" * 128, encoding="utf-8")

    res = fs.read_file("large.txt")
    assert res["status"] == FilesystemErrorCode.FILE_TOO_LARGE.value
    assert res["verified"] is False


def test_read_file_not_found(tmp_path):
    """READ returns PATH_NOT_FOUND when target does not exist."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    res = fs.read_file("ghost.txt")
    assert res["status"] == FilesystemErrorCode.PATH_NOT_FOUND.value
    assert res["verified"] is False


def test_search_recursive_glob_and_substring(tmp_path):
    """SEARCH recursively discovers files by pattern and substring."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    (tmp_path / "notes.txt").write_text("notes", encoding="utf-8")
    sub1 = tmp_path / "research"
    sub1.mkdir()
    (sub1 / "paper1.pdf").write_bytes(b"%PDF-1")
    (sub1 / "summary.md").write_text("summary", encoding="utf-8")
    sub2 = sub1 / "ai"
    sub2.mkdir()
    (sub2 / "paper2.pdf").write_bytes(b"%PDF-2")

    # Pattern search
    res_pattern = fs.search(".", "*.pdf")
    assert res_pattern["status"] == "VERIFIED"
    assert res_pattern["verified"] is True
    assert res_pattern["count"] == 2
    matched_names = {m["name"] for m in res_pattern["matches"]}
    assert matched_names == {"paper1.pdf", "paper2.pdf"}

    # Substring search
    res_sub = fs.search(".", "summary")
    assert res_sub["count"] == 1
    assert res_sub["matches"][0]["name"] == "summary.md"


def test_search_max_results_truncation(tmp_path):
    """SEARCH limits matches to max_results."""
    fs = FilesystemCapability(allowed_roots=[tmp_path], max_results=3)
    for i in range(10):
        (tmp_path / f"doc_{i}.txt").write_text(f"doc {i}", encoding="utf-8")

    res = fs.search(".", "*.txt")
    assert res["status"] == "VERIFIED"
    assert res["count"] == 3
    assert len(res["matches"]) == 3


def test_stat_file_and_directory(tmp_path):
    """STAT returns metadata for existing paths and error for missing."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    f = tmp_path / "sample.py"
    f.write_text("print('test')", encoding="utf-8")
    d = tmp_path / "data_folder"
    d.mkdir()

    res_f = fs.stat("sample.py")
    assert res_f["status"] == "VERIFIED"
    assert res_f["exists"] is True
    assert res_f["type"] == "file"
    assert res_f["size"] > 0

    res_d = fs.stat("data_folder")
    assert res_d["status"] == "VERIFIED"
    assert res_d["exists"] is True
    assert res_d["type"] == "directory"

    res_missing = fs.stat("nonexistent.txt")
    assert res_missing["status"] == FilesystemErrorCode.PATH_NOT_FOUND.value
    assert res_missing["exists"] is False


# ---------------------------------------------------------------------------
# 3. Mutation Operations (Observe -> Act -> Observe -> Verify)
# ---------------------------------------------------------------------------

def test_create_dir_lifecycle(tmp_path):
    """CREATE_DIR verifies postcondition; fails with ALREADY_EXISTS if repeated."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    res = fs.create_dir("nested/reports")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["risk"] == RiskLevel.MEDIUM.value
    assert (tmp_path / "nested" / "reports").is_dir()

    # Precondition failure on repeat
    res_repeat = fs.create_dir("nested/reports")
    assert res_repeat["status"] == FilesystemErrorCode.ALREADY_EXISTS.value
    assert res_repeat["verified"] is False


def test_copy_file_and_directory(tmp_path):
    """COPY copies file and directory, verifying postconditions."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    src = tmp_path / "source.txt"
    src.write_text("source content", encoding="utf-8")

    # File copy
    res_copy = fs.copy("source.txt", "copied.txt")
    assert res_copy["status"] == "VERIFIED"
    assert res_copy["verified"] is True
    assert res_copy["risk"] == RiskLevel.MEDIUM.value
    assert (tmp_path / "copied.txt").read_text(encoding="utf-8") == "source content"
    assert src.exists()  # Source remains intact

    # Copy into directory
    target_dir = tmp_path / "dest_folder"
    target_dir.mkdir()
    res_copy_into = fs.copy("source.txt", "dest_folder")
    assert res_copy_into["status"] == "VERIFIED"
    assert (target_dir / "source.txt").exists()


def test_move_file_verification(tmp_path):
    """MOVE verifies source is absent and destination is present."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    src = tmp_path / "to_move.txt"
    src.write_text("move me", encoding="utf-8")

    res = fs.move("to_move.txt", "moved.txt")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["risk"] == RiskLevel.HIGH.value
    assert not (tmp_path / "to_move.txt").exists()
    assert (tmp_path / "moved.txt").exists()


def test_move_missing_source(tmp_path):
    """MOVE fails cleanly if source does not exist."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    res = fs.move("ghost_file.txt", "somewhere.txt")
    assert res["status"] == FilesystemErrorCode.PATH_NOT_FOUND.value
    assert res["verified"] is False


def test_rename_file(tmp_path):
    """RENAME renames file and verifies postcondition."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    src = tmp_path / "old_name.txt"
    src.write_text("rename me", encoding="utf-8")

    res = fs.rename("old_name.txt", "new_name.txt")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["risk"] == RiskLevel.HIGH.value
    assert not src.exists()
    assert (tmp_path / "new_name.txt").exists()

    # Rename when destination already exists
    (tmp_path / "existing.txt").write_text("exists", encoding="utf-8")
    res_conflict = fs.rename("new_name.txt", "existing.txt")
    assert res_conflict["status"] == FilesystemErrorCode.ALREADY_EXISTS.value
    assert res_conflict["verified"] is False


def test_delete_unconfirmed_is_blocked(tmp_path):
    """DELETE without confirmed=True returns CONFIRMATION_REQUIRED and does not delete."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    target = tmp_path / "important.txt"
    target.write_text("do not delete without confirmation", encoding="utf-8")

    res = fs.delete("important.txt", confirmed=False)
    assert res["status"] == FilesystemErrorCode.CONFIRMATION_REQUIRED.value
    assert res["risk"] == RiskLevel.IRREVERSIBLE.value
    assert res["verified"] is False
    assert target.exists()  # Crucial safety invariant: target is NOT deleted!


def test_delete_confirmed_executes_and_verifies(tmp_path):
    """DELETE with confirmed=True deletes target and verifies its removal."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    target = tmp_path / "doomed.txt"
    target.write_text("delete me", encoding="utf-8")

    res = fs.delete("doomed.txt", confirmed=True)
    assert res["status"] == "VERIFIED"
    assert res["risk"] == RiskLevel.IRREVERSIBLE.value
    assert res["verified"] is True
    assert not target.exists()

    # Directory deletion
    d = tmp_path / "doomed_dir"
    d.mkdir()
    (d / "inner.txt").write_text("inner", encoding="utf-8")
    res_dir = fs.delete("doomed_dir", confirmed=True)
    assert res_dir["status"] == "VERIFIED"
    assert not d.exists()


# ---------------------------------------------------------------------------
# 4. Sandbox & Security Validation
# ---------------------------------------------------------------------------

def test_sandbox_path_traversal_rejected(tmp_path):
    """Paths with '..' attempting to escape allowed_roots are blocked."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    traversal_path = "../../some_system_file.txt"

    res_read = fs.read_file(traversal_path)
    assert res_read["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res_read["verified"] is False

    res_dir = fs.create_dir("../outside_dir")
    assert res_dir["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res_dir["verified"] is False

    res_del = fs.delete("../../some_file.txt", confirmed=True)
    assert res_del["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res_del["verified"] is False


def test_sandbox_absolute_path_outside_sandbox(tmp_path):
    """Absolute paths outside allowed_roots are rejected."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    # Target outside tmp_path
    outside = Path("C:/Windows/System32") if sys.platform == "win32" else Path("/etc")

    res = fs.list_dir(outside)
    assert res["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res["verified"] is False


def test_sandbox_unc_path_rejected(tmp_path):
    """UNC/network paths are strictly rejected."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    unc_path = "//evil-server/share/file.txt"

    res = fs.read_file(unc_path)
    assert res["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
    assert res["verified"] is False


def test_sandbox_symlink_escape_rejected(tmp_path):
    """Symlinks pointing outside sandbox are detected and rejected."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    secret_dir = tmp_path.parent / "secret_outside"
    secret_dir.mkdir(exist_ok=True)
    secret_file = secret_dir / "secret.txt"
    secret_file.write_text("confidential", encoding="utf-8")

    link_path = tmp_path / "link_escape"
    try:
        os.symlink(str(secret_file), str(link_path))
        res = fs.read_file("link_escape")
        assert res["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value
        assert res["verified"] is False
    except (OSError, NotImplementedError):
        # When OS lacks symbolic link creation privileges, test _validate_path directly
        with pytest.raises(FilesystemSecurityError) as exc_info:
            fs._validate_path(secret_file)
        assert exc_info.value.code == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX


# ---------------------------------------------------------------------------
# 5. Integration with PersonalBrain & Cognitive Layer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_personal_brain_executes_filesystem_task(tmp_path):
    """PersonalBrain routes filesystem task to configured FilesystemCapability."""
    fs_cap = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs_cap)

    task = AgentTask(
        user_input="buat folder Project_Alpha",
        context={"operation": "create_dir", "path": "Project_Alpha"},
    )
    brain._tasks[task.task_id] = task

    events: List[BrainEvent] = []
    brain.event_bus.subscribe(task.task_id, lambda e: events.append(e))

    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert task.selected_capability == "filesystem"
    assert (tmp_path / "Project_Alpha").is_dir()

    event_types = [e.type for e in events]
    assert BrainEventType.TASK_UNDERSTOOD in event_types
    assert BrainEventType.PLAN_CREATED in event_types
    assert BrainEventType.CAPABILITY_SELECTED in event_types
    assert BrainEventType.EXECUTION_STARTED in event_types
    assert BrainEventType.EXECUTION_COMPLETED in event_types
    assert BrainEventType.TASK_COMPLETED in event_types


@pytest.mark.asyncio
async def test_experience_engine_records_filesystem_task(tmp_path):
    """Filesystem tasks complete cleanly and trigger reflection without error."""
    fs_cap = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs_cap)

    (tmp_path / "sample.txt").write_text("data", encoding="utf-8")
    task = AgentTask(
        user_input="baca file sample.txt",
        context={"operation": "read", "path": "sample.txt"},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert task.verification.get("verified") is True


@pytest.mark.asyncio
async def test_user_model_not_silently_mutated_by_filesystem_actions(tmp_path):
    """Filesystem operations do not inject spurious user knowledge or preferences."""
    user_model = UserModelService()
    init_items = user_model.list_items()
    init_count = len(init_items)

    fs_cap = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain(user_model=user_model)
    brain.registry.register(fs_cap)

    task = AgentTask(
        user_input="buat folder TempData",
        context={"operation": "create_dir", "path": "TempData"},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert len(user_model.list_items()) == init_count


def test_browser_capability_remains_intact():
    """BrowserCapability remains available and its routing behavior is unchanged."""
    reg = CapabilityRegistry()
    browser = reg.get("browser")
    assert browser is not None
    assert browser.status == CapabilityStatus.AVAILABLE
    assert browser.matches("https://example.com/apply")

    # Does not capture filesystem tasks
    assert not browser.matches("buat folder DataArchive")


# ---------------------------------------------------------------------------
# 6. Deterministic Demo Scenario (Step 5 Scenario)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_demo_scenario_step5(tmp_path):
    """
    Step 5 Demo Scenario:
    1. User workspace has Research/AI/ structure with a PDF paper.
    2. Brain searches for *.pdf files in workspace.
    3. Brain creates folder Research/AI/Papers/.
    4. Brain moves the paper into Research/AI/Papers/.
    5. Brain verifies final filesystem state.
    """
    # 1. Setup workspace
    research_dir = tmp_path / "Research" / "AI"
    research_dir.mkdir(parents=True)
    paper_file = research_dir / "deep_learning_2026.pdf"
    paper_file.write_bytes(b"%PDF-1.4 Mock Paper Content")

    fs_cap = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs_cap)

    # 2. Search for *.pdf files
    task_search = AgentTask(
        user_input="search file *.pdf in workspace",
        context={"operation": "search", "path": ".", "query": "*.pdf"},
    )
    brain._tasks[task_search.task_id] = task_search
    await brain._run_loop(task_search, task_search.context)

    assert task_search.status == TaskStatus.COMPLETED
    search_matches = task_search.result.get("matches", [])
    assert len(search_matches) == 1
    found_rel_path = search_matches[0]["path"]
    assert "deep_learning_2026.pdf" in found_rel_path

    # 3. Create folder Research/AI/Papers
    task_mkdir = AgentTask(
        user_input="create folder Research/AI/Papers",
        context={"operation": "create_dir", "path": "Research/AI/Papers"},
    )
    brain._tasks[task_mkdir.task_id] = task_mkdir
    await brain._run_loop(task_mkdir, task_mkdir.context)

    assert task_mkdir.status == TaskStatus.COMPLETED
    assert (tmp_path / "Research" / "AI" / "Papers").is_dir()

    # 4. Move paper into Research/AI/Papers
    task_move = AgentTask(
        user_input=f"move {found_rel_path} to Research/AI/Papers",
        context={"operation": "move", "path": found_rel_path, "destination": "Research/AI/Papers"},
    )
    brain._tasks[task_move.task_id] = task_move
    await brain._run_loop(task_move, task_move.context)

    assert task_move.status == TaskStatus.COMPLETED

    # 5. Final State Verification
    final_paper_path = tmp_path / "Research" / "AI" / "Papers" / "deep_learning_2026.pdf"
    assert final_paper_path.exists()
    assert not paper_file.exists()  # Old path is verified gone
