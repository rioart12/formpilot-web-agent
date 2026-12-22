"""
Packaged Executable Adapter for PCA Agent Harness.
Spawns and evaluates the compiled dist/PCA/PCA.exe distribution via REST endpoints.
Verifies real-world behavior of the packaged application.
"""

import asyncio
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request

from agent.harness.models import (
    ExecutionRecord,
    HarnessMode,
    LLMUsageMode,
    RecoveryChoice,
    Scenario,
)

logger = logging.getLogger("PCA.Harness.PackagedAdapter")


class PackagedExeAdapter:
    """
    Executes scenarios against the compiled standalone PCA.exe binary.
    """

    def __init__(self, exe_path: Optional[Path] = None, port: int = 8020) -> None:
        self.repo_root = Path.cwd().resolve()
        self.exe_path = (exe_path or self.repo_root / "dist" / "PCA" / "PCA.exe").resolve()
        self.port = port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc: Optional[subprocess.Popen] = None
        self.sandbox_root = (self.repo_root / "workspace" / "sandbox").resolve()
        self.sandbox_root.mkdir(parents=True, exist_ok=True)

    async def start_server(self, timeout_s: float = 20.0) -> bool:
        """Launches PCA.exe and waits for healthy status."""
        if not self.exe_path.exists():
            logger.error("PCA.exe binary does not exist at: %s", self.exe_path)
            return False

        if self.proc is not None and self.proc.poll() is None:
            return True

        cmd = [
            str(self.exe_path),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "--no-browser",
        ]

        env = dict(os.environ)
        env["PCA_TERMINAL_ROOT"] = str(self.sandbox_root)
        env["PCA_WORKSPACE"] = str(self.sandbox_root)
        env["PCA_FILESYSTEM_ROOT"] = str(self.sandbox_root)

        logger.info("Spawning packaged PCA executable: %s on port %d", self.exe_path, self.port)
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(self.exe_path.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )

        health_url = f"{self.base_url}/api/agent/health"
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout_s:
            if self.proc.poll() is not None:
                stdout, stderr = self.proc.communicate()
                logger.error("PCA.exe exited prematurely with code %d:\n%s\n%s", self.proc.returncode, stdout, stderr)
                return False
            try:
                with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                    if resp.status == 200:
                        logger.info("Packaged PCA runtime ready at %s", health_url)
                        return True
            except Exception:
                await asyncio.sleep(0.3)

        logger.error("Timed out waiting for packaged PCA.exe to report healthy.")
        return False

    async def stop_server(self) -> None:
        """Shuts down the spawned PCA.exe process cleanly."""
        if self.proc and self.proc.poll() is None:
            logger.info("Terminating packaged PCA.exe process...")
            self.proc.terminate()
            try:
                self.proc.wait(timeout=4.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2.0)
            self.proc = None

    async def setup_preconditions(self, scenario: Scenario) -> Dict[str, Any]:
        """Preconditions for packaged mode."""
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        # Pre-clean any paths specified in scenario.cleanup to ensure pristine state
        for cl in scenario.cleanup:
            if cl.get("type") == "delete_path":
                p = (self.sandbox_root / cl.get("path", "")).resolve()
                if p.exists() and self.sandbox_root in p.parents:
                    try:
                        if p.is_dir():
                            shutil.rmtree(p)
                        else:
                            p.unlink()
                    except Exception:
                        pass

        ctx: Dict[str, Any] = {}
        for pre in scenario.preconditions:
            p_type = pre.get("type")
            if p_type == "create_file":
                rel = pre.get("path", "")
                target = (self.sandbox_root / rel).resolve()
                target.parent.mkdir(parents=True, exist_ok=True)
                with open(target, "w", encoding="utf-8") as f:
                    f.write(pre.get("content", "Packaged harness content."))
            elif p_type == "create_dir":
                rel = pre.get("path", "")
                target = (self.sandbox_root / rel).resolve()
                target.mkdir(parents=True, exist_ok=True)
            elif p_type == "set_context":
                key = pre.get("key")
                val = pre.get("value")
                if key:
                    ctx[key] = val
        return ctx

    async def execute_scenario(self, scenario: Scenario, timeout_s: float = 20.0) -> ExecutionRecord:
        """Submits task via HTTP to PCA.exe and returns execution record."""
        ready = await self.start_server()
        if not ready:
            return ExecutionRecord(
                scenario_id=scenario.id,
                mode=HarnessMode.PACKAGED_EXE,
                command=scenario.command,
                status="FAILED",
                error="Packaged server failed to start or report healthy.",
            )

        context = await self.setup_preconditions(scenario)
        t_start = time.perf_counter()

        # Submit task
        submit_url = f"{self.base_url}/api/agent/task"
        payload = json.dumps({"input": scenario.command, "context": context}).encode("utf-8")
        req = urllib.request.Request(submit_url, data=payload, headers={"Content-Type": "application/json"})

        task_id = None
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=25.0) as resp:
                    res_data = json.loads(resp.read().decode("utf-8"))
                    task_id = res_data["task_id"]
                    break
            except Exception as exc:
                if attempt == 1:
                    return ExecutionRecord(
                        scenario_id=scenario.id,
                        mode=HarnessMode.PACKAGED_EXE,
                        command=scenario.command,
                        status="FAILED",
                        error=f"Task submission failed: {exc}",
                    )
                await asyncio.sleep(0.5)

        # Poll task status
        poll_url = f"{self.base_url}/api/agent/task/{task_id}"
        task_data: Dict[str, Any] = {}
        terminal_states = {"COMPLETED", "FAILED", "BLOCKED", "AWAITING_USER"}

        while time.perf_counter() - t_start < timeout_s:
            try:
                with urllib.request.urlopen(poll_url, timeout=3.0) as resp:
                    task_data = json.loads(resp.read().decode("utf-8"))
                    if task_data.get("status") in terminal_states:
                        break
            except Exception:
                pass
            await asyncio.sleep(0.2)

        elapsed_ms = (time.perf_counter() - t_start) * 1000.0

        ctx_res = task_data.get("context", {})
        interp_meta = ctx_res.get("interpretation_metadata", {})
        router_telemetry = interp_meta.get("router_telemetry", {})
        llm_used = router_telemetry.get("llm_used", False)
        llm_mode = LLMUsageMode.USED if llm_used else LLMUsageMode.NOT_USED

        subgoals = task_data.get("subgoals", [])
        status = task_data.get("status", "TIMEOUT" if elapsed_ms >= timeout_s * 1000 else "UNKNOWN")

        recovery_action = RecoveryChoice.NONE
        if status in ("AWAITING_USER", "AWAITING_CONFIRMATION"):
            recovery_action = RecoveryChoice.ASK
        elif status in ("FAILED", "BLOCKED"):
            recovery_action = RecoveryChoice.STOP

        output_parts: List[str] = []
        res = task_data.get("result")
        if isinstance(res, dict):
            if res.get("output"):
                output_parts.append(str(res["output"]))
            elif res.get("stdout"):
                output_parts.append(str(res["stdout"]))
            else:
                output_parts.append(str(res))
        elif res:
            output_parts.append(str(res))

        for sg in subgoals:
            sg_res = sg.get("result")
            if isinstance(sg_res, dict):
                if sg_res.get("output"):
                    output_parts.append(str(sg_res["output"]))
                elif sg_res.get("stdout"):
                    output_parts.append(str(sg_res["stdout"]))

        output_text = "\n".join(output_parts) if output_parts else (str(res) if res else None)

        return ExecutionRecord(
            scenario_id=scenario.id,
            mode=HarnessMode.PACKAGED_EXE,
            command=scenario.command,
            task_id=task_id,
            status=status,
            subgoals=subgoals,
            selected_capability=task_data.get("selected_capability"),
            router_decision=router_telemetry.get("routing_decision"),
            llm_used=llm_used,
            llm_usage_mode=llm_mode,
            error=task_data.get("error"),
            output_text=output_text,
            verification_data=task_data.get("verification", {}),
            latencies={"total_ms": round(elapsed_ms, 2)},
            spawned_pids=[],
            created_paths=[],
            observed_external_state={},
            recovery_action=recovery_action,
        )

    async def teardown_cleanup(self, scenario: Scenario, record: ExecutionRecord) -> None:
        """Cleans up created test paths inside packaged sandbox."""
        for cl in scenario.cleanup:
            if cl.get("type") == "delete_path":
                p = (self.sandbox_root / cl.get("path", "")).resolve()
                if p.exists() and self.sandbox_root in p.parents:
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        try:
                            p.unlink()
                        except Exception:
                            pass
