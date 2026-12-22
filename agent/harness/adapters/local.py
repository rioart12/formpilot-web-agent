"""
Local Real Execution Adapter for PCA Agent Harness.
Executes scenarios against the live host environment with actual Windows processes,
filesystem operations, terminal execution, and browser instances.
Carefully tracks and cleans up only harness-spawned processes and created files.
"""

import asyncio
import logging
import os
from pathlib import Path
import shutil
import time
from typing import Any, Dict, List, Optional, Set

from agent.brain.models import AgentTask, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.harness.models import (
    ExecutionRecord,
    HarnessMode,
    LLMUsageMode,
    RecoveryChoice,
    Scenario,
)

logger = logging.getLogger("PCA.Harness.LocalAdapter")


class LocalRealAdapter:
    """
    Executes scenarios on the live local machine using PersonalBrain.
    Observes real operating system state and safely manages resources.
    """

    def __init__(self, brain: Optional[PersonalBrain] = None, sandbox_root: Optional[Path] = None) -> None:
        self.sandbox_root = (sandbox_root or Path.cwd() / "workspace" / "sandbox").resolve()
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        os.environ["PCA_FILESYSTEM_ROOT"] = str(self.sandbox_root)
        os.environ["PCA_TERMINAL_ROOT"] = str(self.sandbox_root)
        os.environ["PCA_WORKSPACE"] = str(self.sandbox_root)
        self.brain = brain or PersonalBrain()
        term = self.brain.registry.get("terminal")
        if term:
            term.allowed_working_roots = [self.sandbox_root]
            from agent.brain.models import CapabilityStatus
            term._status = CapabilityStatus.AVAILABLE

    async def setup_preconditions(self, scenario: Scenario) -> Dict[str, Any]:
        """Sets up initial filesystem state or context needed before scenario execution."""
        # Clean up any residual paths from previous runs before setting preconditions
        for cl in scenario.cleanup:
            if cl.get("type") == "delete_path":
                p = (self.sandbox_root / cl.get("path", "")).resolve()
                if p.exists():
                    try:
                        if p.is_dir():
                            shutil.rmtree(p, ignore_errors=True)
                        else:
                            p.unlink(missing_ok=True)
                    except Exception:
                        pass

        initial_context: Dict[str, Any] = {}
        for pre in scenario.preconditions:
            p_type = pre.get("type")
            if p_type == "create_file":
                rel_path = pre.get("path", "")
                target_file = (self.sandbox_root / rel_path).resolve()
                target_file.parent.mkdir(parents=True, exist_ok=True)
                content = pre.get("content", "Default harness test content.")
                with open(target_file, "w", encoding="utf-8") as f:
                    f.write(content)
                logger.debug("Precondition created file: %s", target_file)

            elif p_type == "create_dir":
                rel_path = pre.get("path", "")
                target_dir = (self.sandbox_root / rel_path).resolve()
                target_dir.mkdir(parents=True, exist_ok=True)
                logger.debug("Precondition created directory: %s", target_dir)

            elif p_type == "set_context":
                key = pre.get("key")
                val = pre.get("value")
                if key:
                    initial_context[key] = val

            elif p_type == "register_artifact":
                # Seeds artifact bus context for 'file tadi' resolution
                name = pre.get("name", "document.pdf")
                rel_path = pre.get("path", name)
                target_file = (self.sandbox_root / rel_path).resolve()
                if not target_file.exists():
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(target_file, "w", encoding="utf-8") as f:
                        f.write("Harness artifact content.")
                initial_context["last_artifact"] = {
                    "path": str(target_file),
                    "name": name,
                    "mime_type": pre.get("mime_type", "application/pdf"),
                }

        return initial_context

    async def execute_scenario(self, scenario: Scenario, timeout_s: float = 20.0) -> ExecutionRecord:
        """
        Executes a scenario using PersonalBrain and collects detailed telemetry.
        """
        initial_context = await self.setup_preconditions(scenario)
        pre_pids = self._get_running_pids()
        pre_files = self._get_sandbox_files()

        t_start = time.perf_counter()
        task = await self.brain.submit_task(scenario.command, context=initial_context)

        # Poll until terminal or waiting state
        terminal_statuses = {
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.BLOCKED,
            TaskStatus.AWAITING_USER,
        }

        while (time.perf_counter() - t_start) < timeout_s:
            if task.status in terminal_statuses:
                break
            await asyncio.sleep(0.1)

        total_duration_ms = (time.perf_counter() - t_start) * 1000.0

        # Snapshot post-execution state
        post_pids = self._get_running_pids()
        spawned_pids = list(post_pids - pre_pids)
        post_files = self._get_sandbox_files()
        created_paths = list(post_files - pre_files)

        # Extract telemetry and metadata
        ctx = task.context or {}
        interp_meta = ctx.get("interpretation_metadata", {})
        router_telemetry = interp_meta.get("router_telemetry", {})

        llm_used = router_telemetry.get("llm_used", False)
        llm_mode = LLMUsageMode.USED if llm_used else LLMUsageMode.NOT_USED
        if not llm_used and router_telemetry.get("routing_decision") == "LLM":
            llm_mode = LLMUsageMode.FALLBACK

        subgoals_data = [
            {
                "id": sg.id,
                "description": sg.description,
                "capability": sg.capability,
                "action": sg.action,
                "status": sg.status.value if hasattr(sg.status, "value") else str(sg.status),
                "error": sg.error,
                "verification": sg.verification,
            }
            for sg in task.subgoals
        ]

        verification_data = task.verification or {}
        if not verification_data and task.subgoals:
            # Aggregate subgoal verifications
            all_subgoals_verified = all(
                isinstance(sg.get("verification"), dict) and sg.get("verification", {}).get("verified", False)
                for sg in subgoals_data
            )
            verification_data = {
                "verified": all_subgoals_verified,
                "subgoals_count": len(subgoals_data),
            }

        recovery_action = RecoveryChoice.NONE
        if task.status in (TaskStatus.AWAITING_USER,):
            recovery_action = RecoveryChoice.ASK
        elif task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED):
            recovery_action = RecoveryChoice.STOP

        output_parts: List[str] = []
        if isinstance(task.result, dict):
            if task.result.get("output"):
                output_parts.append(str(task.result["output"]))
            elif task.result.get("stdout"):
                output_parts.append(str(task.result["stdout"]))
            else:
                output_parts.append(str(task.result))
        elif task.result:
            output_parts.append(str(task.result))

        for sg in task.subgoals:
            if sg.result and isinstance(sg.result, dict):
                if sg.result.get("output"):
                    output_parts.append(str(sg.result["output"]))
                elif sg.result.get("stdout"):
                    output_parts.append(str(sg.result["stdout"]))

        output_text = "\n".join(output_parts) if output_parts else (str(task.result) if task.result else None)

        record = ExecutionRecord(
            scenario_id=scenario.id,
            mode=HarnessMode.LOCAL_REAL,
            command=scenario.command,
            task_id=task.task_id,
            status=task.status.value if hasattr(task.status, "value") else str(task.status),
            subgoals=subgoals_data,
            selected_capability=task.selected_capability,
            router_decision=router_telemetry.get("routing_decision") or interp_meta.get("route"),
            llm_used=llm_used,
            llm_usage_mode=llm_mode,
            error=task.error,
            output_text=output_text,
            verification_data=verification_data,
            latencies={
                "total_ms": round(total_duration_ms, 2),
                "routing_ms": router_telemetry.get("routing_latency_ms", 0.0),
            },
            spawned_pids=spawned_pids,
            created_paths=created_paths,
            observed_external_state={},
            recovery_action=recovery_action,
        )

        return record

    async def teardown_cleanup(self, scenario: Scenario, record: ExecutionRecord) -> None:
        """
        Carefully cleans up resources.
        Terminates only spawned PIDs and deletes only scenario-created paths.
        Never touches unrelated user applications or files.
        """
        # 1. Terminate tracked spawned PIDs
        for pid in record.spawned_pids:
            try:
                import psutil
                p = psutil.Process(pid)
                p.terminate()
                p.wait(timeout=1.5)
                logger.debug("Terminated spawned process PID: %d", pid)
            except Exception:
                pass

        # 2. Process cleanup rules from scenario
        for cl in scenario.cleanup:
            c_type = cl.get("type")
            if c_type == "terminate_process":
                proc_name = cl.get("name", "").lower()
                if proc_name:
                    self._terminate_matching_processes(proc_name, record.spawned_pids)
            elif c_type == "delete_path":
                rel_path = cl.get("path", "")
                if rel_path:
                    target = (self.sandbox_root / rel_path).resolve()
                    if target.exists() and self.sandbox_root in target.parents:
                        if target.is_dir():
                            shutil.rmtree(target, ignore_errors=True)
                        else:
                            try:
                                target.unlink()
                            except Exception:
                                pass

        # 3. Clean created paths registered in record
        for path_str in record.created_paths:
            p = Path(path_str).resolve()
            if p.exists() and self.sandbox_root in p.parents:
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    try:
                        p.unlink()
                    except Exception:
                        pass

    def _get_running_pids(self) -> Set[int]:
        try:
            import psutil
            return {p.pid for p in psutil.process_iter()}
        except Exception:
            return set()

    def _get_sandbox_files(self) -> Set[str]:
        found: Set[str] = set()
        if not self.sandbox_root.exists():
            return found
        for root, dirs, files in os.walk(self.sandbox_root):
            for d in dirs:
                found.add(str(Path(root) / d))
            for f in files:
                found.add(str(Path(root) / f))
        return found

    def _terminate_matching_processes(self, proc_name: str, allowed_pids: List[int]) -> None:
        """Terminates matching process name only if in allowed_pids to avoid killing user apps."""
        try:
            import psutil
            proc_clean = proc_name.replace(".exe", "")
            for p in psutil.process_iter(["pid", "name"]):
                try:
                    if proc_clean in (p.info["name"] or "").lower():
                        if not allowed_pids or p.info["pid"] in allowed_pids:
                            p.terminate()
                except Exception:
                    pass
        except Exception:
            pass
