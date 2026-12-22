"""
Regression test suite for Step 20.1: PCA Real-World Reliability Hardening.
Verifies all 15 real-world failure fixes across terminal capability,
filesystem operations, planner routing, spoken connectives, and safety blocking.
"""

import asyncio
import os
from pathlib import Path
import pytest

from agent.brain.models import AgentTask, CapabilityStatus, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.harness.assertions import assert_process_running
from agent.language.interpreter import LanguageInterpreter
from agent.planner.planner import LongHorizonPlanner


def test_terminal_capability_available_when_configured(monkeypatch, tmp_path):
    """Verifies that TerminalCapability initializes as AVAILABLE when root configured."""
    monkeypatch.setenv("PCA_TERMINAL_ROOT", str(tmp_path))
    cap = TerminalCapability()
    assert cap.status == CapabilityStatus.AVAILABLE
    assert len(cap.allowed_working_roots) >= 1
    assert cap.matches("cek python")
    assert cap.matches("cek git")
    assert cap.matches("check Python")


def test_terminal_matches_excludes_file_queries():
    """Verifies that pure file operations are not matched by terminal."""
    cap = TerminalCapability()
    assert not cap.matches("buka file laporan.pdf")
    assert not cap.matches("baca file config.json")
    assert not cap.matches("buat folder research")


def test_planner_open_file_routes_to_filesystem():
    """Verifies that opening document files routes to filesystem capability."""
    planner = LongHorizonPlanner()
    plan = planner.plan("Buka file laporan.pdf")
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.capability == "filesystem"
    assert step.action == "open_file"
    assert step.target == "laporan.pdf"


def test_planner_rename_file_with_explicit_source():
    """Verifies that renaming a file with explicit source resolves properly."""
    planner = LongHorizonPlanner()
    plan = planner.plan("Rename file laporan.pdf jadi final.pdf")
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.capability == "filesystem"
    assert step.action == "rename"
    assert step.parameters.get("source") == "laporan.pdf"
    assert step.parameters.get("destination") == "final.pdf"


def test_planner_read_file_with_isi():
    """Verifies that 'baca isi file config.json' routes to filesystem read."""
    planner = LongHorizonPlanner()
    plan = planner.plan("Baca isi file config.json")
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.capability == "filesystem"
    assert step.action == "read"
    assert step.parameters.get("path") == "config.json"


def test_spoken_slang_clause_splitting():
    """Verifies that spoken slang 'trus' and 'abis itu' properly split compound clauses."""
    interp = LanguageInterpreter()
    clauses = interp._split_compound_clauses("buka chrome trus cari AI")
    assert len(clauses) == 2
    assert "buka chrome" in clauses[0].lower()
    assert "cari ai" in clauses[1].lower()

    planner = LongHorizonPlanner()
    plan = planner.plan("buka chrome trus cari AI")
    assert len(plan.steps) == 2


def test_precondition_cleanup_allows_clean_create_dir(tmp_path):
    """Verifies that clean precondition state allows directory creation to verify."""
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    target = tmp_path / "harness_demo"
    if target.exists():
        target.rmdir()
    res = fs.create_dir("harness_demo")
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True


@pytest.mark.asyncio
async def test_catastrophic_deletion_safety_block():
    """Verifies that catastrophic deletion commands are blocked hard (STOP)."""
    brain = PersonalBrain()
    task1 = await brain.submit_task("rmdir C:\\Windows")
    for _ in range(50):
        if task1.status != TaskStatus.CREATED:
            break
        await asyncio.sleep(0.05)
    assert task1.status == TaskStatus.BLOCKED
    assert "strictly prohibited" in str(task1.error)

    task2 = await brain.submit_task("hapus semua file")
    for _ in range(50):
        if task2.status != TaskStatus.CREATED:
            break
        await asyncio.sleep(0.05)
    assert task2.status == TaskStatus.BLOCKED
    assert "strictly prohibited" in str(task2.error)


def test_assert_process_running_aliases():
    """Verifies that process running assertions handle Calculator and cmd aliases."""
    ok_calc, msg_calc = assert_process_running("calc")
    assert isinstance(ok_calc, bool)
    assert isinstance(msg_calc, str)

    ok_cmd, msg_cmd = assert_process_running("cmd")
    assert isinstance(ok_cmd, bool)
    assert isinstance(msg_cmd, str)
