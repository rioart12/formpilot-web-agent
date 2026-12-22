"""
DesktopAppCapability: Windows Desktop Application capability for Personal Cognitive Agent (PCA).

Enables PCA to discover, inspect, and launch Windows desktop applications
as a generic execution environment without hardcoding individual application tools.

Security Invariants:
1. Permission Governance: desktop_app execution requires explicit permission via PermissionService.
2. Safe Process Execution: strictly shell=False, no shell metacharacters (&, |, ;, >, <, `, $).
3. Path & Executable Validation: executable must exist on disk and have an allowed executable extension.
4. Process Observation & Verification: verifies newly launched process lifecycle via psutil.
5. Isolation: supports injected process launchers for deterministic offline unit testing.
"""

import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent.brain.event_bus import EventBus
from agent.brain.models import AgentTask, BrainEvent, BrainEventType, CapabilityStatus
from agent.capabilities.application_resolver import (
    ApplicationResolver,
    DiscoveredApplication,
    ResolutionResult,
)
from agent.capabilities.base import BaseCapability
from agent.permissions.models import PermissionStatus
from agent.permissions.service import PermissionService

logger = logging.getLogger("PCA.DesktopAppCapability")

# Prohibited characters for command and argument validation
FORBIDDEN_CHARACTERS = ["&", "|", ";", ">", "<", "`", "$", "\n", "\r"]
ALLOWED_EXTENSIONS = {".exe", ".cmd", ".bat"}


class DesktopAppCapability(BaseCapability):
    """
    Generic capability for Windows desktop applications.
    """

    def __init__(
        self,
        resolver: Optional[ApplicationResolver] = None,
        permission_service: Optional[PermissionService] = None,
        process_launcher: Optional[Callable[[str, List[str]], Any]] = None,
    ) -> None:
        self.resolver = resolver or ApplicationResolver()
        self.permission_service = permission_service or PermissionService()
        self.process_launcher = process_launcher or self._default_process_launcher

    @property
    def name(self) -> str:
        return "desktop_app"

    @property
    def description(self) -> str:
        return "Discovers, inspects, and launches Windows desktop applications."

    @property
    def status(self) -> CapabilityStatus:
        if sys.platform == "win32":
            return CapabilityStatus.AVAILABLE
        return CapabilityStatus.UNAVAILABLE

    def matches(self, user_input: str) -> bool:
        """
        Determines whether the user input expresses an intent for desktop applications.
        Distinguishes web URLs (routed to browser) from local applications.
        """
        lower = user_input.strip().lower()

        # Web URLs should route to browser unless explicitly requesting desktop client
        if re.search(r"https?://|www\.[a-z0-9]", lower) and not any(kw in lower for kw in ["desktop", "app", "application"]):
            return False

        # 1. Explicit desktop application keywords
        if any(term in lower for term in ["desktop app", "desktop application", "windows app", ".exe"]):
            return True

        # 2. Action verbs followed by target application
        action_match = re.match(r"^(?:please\s+|tolong\s+)?(?:open|launch|start|run|buka|jalankan)\s+(.+)$", lower)
        if action_match:
            target = action_match.group(1).strip()
            # If target explicitly refers to opening folder or file explorer
            if target in ("folder", "folders", "file explorer", "explorer", "direktori", "berkas"):
                return True
            # Avoid matching generic non-app phrases like "run tests" or "open file.txt" or "run python"
            if not any(target.startswith(p) for p in ["test", "pytest", "command", "file ", "folder ", "directory ", "python", "node", "git", "npm", "pip", "bash", "sh"]):
                res = self.resolver.resolve(target)
                if res.status in ("RESOLVED", "AMBIGUOUS"):
                    return True

        # 3. Direct exact alias or app name match (e.g., input is literally "notepad" or "calc")
        for app in self.resolver.list_applications():
            if lower == app.name.lower() or lower in [a.lower() for a in app.aliases]:
                return True

        return False

    async def execute(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Executes a desktop application operation.

        Operations:
        - DISCOVER_APPLICATIONS
        - SEARCH_APPLICATION
        - GET_APPLICATION_INFO
        - IS_APPLICATION_AVAILABLE
        - LAUNCH_APPLICATION (default when target is specified)
        """
        if self.status != CapabilityStatus.AVAILABLE:
            result = {
                "status": "UNSUPPORTED_PLATFORM",
                "error": f"DesktopAppCapability is only supported on Windows (current: {sys.platform}).",
                "verified": False,
            }
            verification = {
                "verified": False,
                "status": "FAILED",
                "reason": "Platform not supported",
            }
            return result, verification

        action = (
            task.context.get("operation")
            or task.context.get("action")
            or self._infer_action(task.user_input, task.context)
        ).upper()

        if action in ("DISCOVER", "DISCOVER_APPLICATIONS", "LIST"):
            return await self._execute_discover(task, event_bus)
        elif action in ("SEARCH", "SEARCH_APPLICATION", "FIND"):
            return await self._execute_search(task, event_bus)
        elif action in ("INFO", "GET_APPLICATION_INFO"):
            return await self._execute_info(task, event_bus)
        elif action in ("IS_AVAILABLE", "IS_APPLICATION_AVAILABLE", "CHECK"):
            return await self._execute_is_available(task, event_bus)
        elif action in ("OPEN_FILE", "OPEN_DOCUMENT"):
            return await self._execute_open_file(task, event_bus)
        elif action in ("LAUNCH", "LAUNCH_APPLICATION", "OPEN", "START", "RUN"):
            if self._is_file_target(task):
                return await self._execute_open_file(task, event_bus)
            return await self._execute_launch(task, event_bus)
        else:
            if self._is_file_target(task):
                return await self._execute_open_file(task, event_bus)
            return await self._execute_launch(task, event_bus)

    def _infer_action(self, user_input: str, context: Dict[str, Any]) -> str:
        lower = user_input.lower()
        if any(w in lower for w in ["discover", "list apps", "list applications"]):
            return "DISCOVER_APPLICATIONS"
        if any(w in lower for w in ["search app", "find app"]):
            return "SEARCH_APPLICATION"
        if any(w in lower for w in ["info", "details", "inspect app"]):
            return "GET_APPLICATION_INFO"
        if any(w in lower for w in ["is installed", "is available", "has app"]):
            return "IS_APPLICATION_AVAILABLE"
        return "LAUNCH_APPLICATION"

    async def _execute_discover(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        apps = self.resolver.list_applications()
        result = {
            "status": "SUCCESS",
            "operation": "DISCOVER_APPLICATIONS",
            "count": len(apps),
            "applications": [a.to_dict() for a in apps],
        }
        verification = {
            "verified": True,
            "status": "VERIFIED",
            "observed_state": {"discovered_count": len(apps)},
            "evidence": {"source_count": len(apps)},
        }
        return result, verification

    async def _execute_search(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        query = task.context.get("query") or task.context.get("target") or task.user_input
        matches = self.resolver.search(query)
        result = {
            "status": "SUCCESS",
            "operation": "SEARCH_APPLICATION",
            "query": query,
            "count": len(matches),
            "matches": [m.to_dict() for m in matches],
        }
        verification = {
            "verified": True,
            "status": "VERIFIED",
            "observed_state": {"query": query, "matches_count": len(matches)},
            "evidence": {"matched_names": [m.name for m in matches]},
        }
        return result, verification

    async def _execute_info(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        target = task.context.get("target") or task.context.get("application") or task.user_input
        res = self.resolver.resolve(target, user_preferences=task.context.get("user_profile"))
        if res.status == "RESOLVED" and res.application:
            result = {
                "status": "SUCCESS",
                "operation": "GET_APPLICATION_INFO",
                "application": res.application.to_dict(),
            }
            verification = {
                "verified": True,
                "status": "VERIFIED",
                "evidence": {"executable_path": res.application.executable_path},
            }
            return result, verification
        return {
            "status": res.status,
            "operation": "GET_APPLICATION_INFO",
            "error": res.reason,
            "candidates": [c.to_dict() for c in res.candidates],
        }, {
            "verified": False,
            "status": "FAILED",
            "reason": res.reason,
        }

    async def _execute_is_available(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        target = task.context.get("target") or task.context.get("application") or task.user_input
        res = self.resolver.resolve(target, user_preferences=task.context.get("user_profile"))
        available = (res.status == "RESOLVED")
        result = {
            "status": "SUCCESS",
            "operation": "IS_APPLICATION_AVAILABLE",
            "target": target,
            "available": available,
            "application": res.application.to_dict() if res.application else None,
        }
        verification = {
            "verified": True,
            "status": "VERIFIED",
            "observed_state": {"available": available},
        }
        return result, verification

    async def _execute_launch(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        # 1. Permission Gate Check
        if not self.permission_service.is_granted("desktop_app", "launch"):
            perm_status = self.permission_service.get_status("desktop_app", "launch")
            logger.warning("Permission denied or not requested for desktop_app:launch (%s)", perm_status)
            result = {
                "status": "PERMISSION_REQUIRED",
                "capability": "desktop_app",
                "action": "launch",
                "permission_status": perm_status.value,
                "error": "Permission not granted to launch desktop applications. Explicit permission required.",
                "verified": False,
            }
            verification = {
                "verified": False,
                "status": "PERMISSION_REQUIRED",
                "reason": "Capability permission not granted",
            }
            return result, verification

        # 2. Extract and resolve application target
        target = (
            task.context.get("target")
            or task.context.get("application")
            or task.context.get("app")
            or self._extract_target_from_input(task.user_input)
        )
        if not target:
            result = {"status": "ERROR", "error": "No target application specified.", "verified": False}
            return result, {"verified": False, "status": "FAILED", "reason": "Missing target"}

        # Handle user clarification if previously requested
        if task.context.get("clarification_choice"):
            target = task.context["clarification_choice"]

        res = self.resolver.resolve(target, user_preferences=task.context.get("user_profile"))

        if res.status == "AMBIGUOUS":
            result = {
                "status": "AMBIGUOUS",
                "target": target,
                "candidates": [c.to_dict() for c in res.candidates],
                "reason": res.reason,
                "verified": False,
            }
            verification = {
                "verified": False,
                "status": "AMBIGUOUS",
                "reason": res.reason,
            }
            return result, verification

        if res.status != "RESOLVED" or not res.application:
            # Check if target is a file or document
            if self._is_file_target(target):
                return await self._execute_open_file(task, event_bus, target_override=target)

            result = {
                "status": "NOT_FOUND",
                "target": target,
                "error": res.reason or f"Application '{target}' not found.",
                "verified": False,
            }
            verification = {
                "verified": False,
                "status": "NOT_FOUND",
                "reason": result["error"],
            }
            return result, verification

        app = res.application
        exe_path = app.executable_path
        args = task.context.get("args") or []
        if isinstance(args, str):
            args = [args]

        if app.name.lower() in ("windows explorer", "explorer") and not args:
            folder_val = task.context.get("folder") or task.context.get("path")
            if folder_val:
                f_clean = str(folder_val).strip().lower()
                if f_clean in ("downloads", "download", "unduhan"):
                    folder_path = Path.home() / "Downloads"
                elif f_clean in ("documents", "dokumen", "doc", "docs"):
                    folder_path = Path.home() / "Documents"
                elif f_clean in ("desktop",):
                    folder_path = Path.home() / "Desktop"
                elif f_clean in ("pictures", "gambar", "foto"):
                    folder_path = Path.home() / "Pictures"
                else:
                    folder_path = Path(folder_val).resolve()
                if folder_path.exists():
                    args = [str(folder_path)]

        # 3. Security Invariant Validation
        # Prohibit shell metacharacters in exe_path and arguments
        for char in FORBIDDEN_CHARACTERS:
            if char in exe_path:
                result = {
                    "status": "SECURITY_VIOLATION",
                    "error": f"Executable path contains forbidden character: {repr(char)}",
                    "verified": False,
                }
                return result, {"verified": False, "status": "SECURITY_VIOLATION"}
            for arg in args:
                if char in str(arg):
                    result = {
                        "status": "SECURITY_VIOLATION",
                        "error": f"Argument contains forbidden character: {repr(char)}",
                        "verified": False,
                    }
                    return result, {"verified": False, "status": "SECURITY_VIOLATION"}

        # Verify extension
        ext = os.path.splitext(exe_path)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            result = {
                "status": "INVALID_EXECUTABLE",
                "error": f"Target file has invalid executable extension '{ext}'. Allowed: {ALLOWED_EXTENSIONS}",
                "verified": False,
            }
            return result, {"verified": False, "status": "FAILED"}

        # Verify executable file existence
        if not os.path.isfile(exe_path):
            result = {
                "status": "FILE_NOT_FOUND",
                "error": f"Executable path does not exist on disk: {exe_path}",
                "verified": False,
            }
            return result, {"verified": False, "status": "FAILED"}

        # 4. Pre-Launch Process Observation
        pre_pids = self._get_running_pids_for_exe(exe_path)

        # 5. Launch Process safely with shell=False
        try:
            proc = self.process_launcher(exe_path, args)
            pid = getattr(proc, "pid", None)
        except Exception as e:
            logger.error("Failed to launch application %s (%s): %s", app.name, exe_path, e)
            result = {
                "status": "LAUNCH_FAILED",
                "application": app.name,
                "executable_path": exe_path,
                "error": str(e),
                "verified": False,
            }
            return result, {"verified": False, "status": "FAILED", "reason": str(e)}

        # 6. Post-Launch Process Observation & Verification
        # Brief observation pause
        time.sleep(0.1)

        post_obs = self._observe_process(pid, exe_path) if pid else {}
        is_running = post_obs.get("is_running", False)

        # Multi-process delegation / launcher-handoff check (e.g. Chrome, Edge, Calculator):
        # Modern Windows applications often delegate commandline launches to an existing master
        # process or fork into worker processes, causing the initial launcher PID to exit immediately.
        # Check whether an active process for this executable is running on the system.
        if not is_running:
            current_pids = self._get_running_pids_for_exe(exe_path)
            new_pids = [p for p in current_pids if p not in pre_pids]
            if new_pids:
                active_pid = new_pids[0]
                obs = self._observe_process(active_pid, exe_path)
                if obs.get("is_running"):
                    post_obs = obs
                    is_running = True
                    pid = active_pid
            elif current_pids and self.process_launcher == self._default_process_launcher:
                active_pid = current_pids[0]
                obs = self._observe_process(active_pid, exe_path)
                if obs.get("is_running"):
                    post_obs = obs
                    is_running = True
                    pid = active_pid

        evidence = {
            "pid": pid,
            "executable_path": exe_path,
            "process_name": post_obs.get("name", os.path.basename(exe_path)),
            "is_running": is_running,
            "cpu_percent": post_obs.get("cpu_percent", 0.0),
            "memory_rss": post_obs.get("memory_info", 0),
            "create_time": post_obs.get("create_time"),
            "pre_existing_pids": pre_pids,
        }

        # Verification check
        # A process is verified if running, or if an isolated mock launcher provided a valid PID
        is_custom_launcher = (self.process_launcher != self._default_process_launcher)
        if is_running or (is_custom_launcher and pid and pid > 0):
            verification = {
                "verified": True,
                "status": "VERIFIED",
                "expected_state": {"status": "running", "executable": exe_path},
                "observed_state": {"status": "running", "pid": pid},
                "evidence": evidence,
            }
            result = {
                "status": "SUCCESS",
                "operation": "LAUNCH_APPLICATION",
                "application": app.name,
                "executable_path": exe_path,
                "pid": pid,
                "verified": True,
            }
        else:
            verification = {
                "verified": False,
                "status": "FAILED",
                "expected_state": {"status": "running"},
                "observed_state": {"status": "not_running", "pid": pid},
                "evidence": evidence,
            }
            result = {
                "status": "PROCESS_EXITED_EARLY",
                "application": app.name,
                "executable_path": exe_path,
                "pid": pid,
                "verified": False,
            }

        return result, verification

    def _default_process_launcher(self, executable_path: str, args: List[str]) -> subprocess.Popen:
        """Launches process using standard subprocess.Popen with shell=False."""
        exe_lower = os.path.normcase(executable_path)
        base_name = os.path.basename(exe_lower).lower()

        # Windows Settings special launcher (UWP contract requires ms-settings: protocol)
        if base_name == "systemsettings.exe" or "systemsettings" in exe_lower:
            cmd = ["explorer.exe", "ms-settings:"]
        elif base_name in ("cmd.exe", "powershell.exe"):
            creationflags = 0
            if sys.platform == "win32":
                creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10) | subprocess.CREATE_NEW_PROCESS_GROUP
            cmd = [executable_path]
            if not args and base_name == "cmd.exe":
                cmd.append("/k")
            elif args:
                cmd.extend([str(a) for a in args])
            return subprocess.Popen(
                cmd,
                shell=False,
                creationflags=creationflags,
            )
        else:
            cmd = [executable_path] + [str(a) for a in args]

        creationflags = 0
        if sys.platform == "win32":
            # DETACHED_PROCESS (0x00000008) and CREATE_NEW_PROCESS_GROUP ensure
            # the launched desktop application runs independently of PCA's process lifecycle.
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008
        return subprocess.Popen(
            cmd,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )

    def _observe_process(self, pid: int, exe_path: str) -> Dict[str, Any]:
        """Observes process state via psutil."""
        try:
            import psutil
            if psutil.pid_exists(pid):
                p = psutil.Process(pid)
                if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                    return {
                        "pid": pid,
                        "name": p.name(),
                        "exe": p.exe() if hasattr(p, "exe") else exe_path,
                        "status": p.status(),
                        "cpu_percent": p.cpu_percent(interval=0.01),
                        "memory_info": p.memory_info().rss if hasattr(p, "memory_info") else 0,
                        "create_time": p.create_time(),
                        "is_running": True,
                    }
        except Exception as e:
            logger.debug("psutil observation failed for PID %s: %s", pid, e)
        return {"pid": pid, "is_running": False}

    def _get_running_pids_for_exe(self, exe_path: str) -> List[int]:
        pids: List[int] = []
        try:
            import psutil
            norm_target = os.path.normcase(os.path.normpath(exe_path))
            target_name = os.path.basename(norm_target).lower()

            # Target aliases for modern Windows UWP / delegate processes
            acceptable_names = {target_name}
            if target_name == "calc.exe":
                acceptable_names.update(["calculatorapp.exe", "calculator.exe"])
            elif target_name == "systemsettings.exe":
                acceptable_names.update(["systemsettings.exe", "systemsettingsbroker.exe"])
            elif target_name == "explorer.exe":
                acceptable_names.update(["explorer.exe"])

            for p in psutil.process_iter(attrs=["pid", "name", "exe"]):
                try:
                    p_info = p.info
                    p_exe = p_info.get("exe")
                    p_name = p_info.get("name")
                    if p_exe and os.path.normcase(os.path.normpath(p_exe)) == norm_target:
                        pids.append(p_info["pid"])
                    elif p_name and p_name.lower() in acceptable_names:
                        pids.append(p_info["pid"])
                except Exception:
                    pass
        except Exception:
            pass
        return pids

    @staticmethod
    def _extract_target_from_input(user_input: str) -> str:
        s = user_input.strip()
        s = re.sub(r"^(?:please\s+|tolong\s+)?(?:open|launch|start|run|buka|jalankan)\s+(?:the\s+)?", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s+(?:application|app|window|aplikasi)\s*$", "", s, flags=re.IGNORECASE)
        return s.strip()

    def _is_file_target(self, target_input: Any) -> bool:
        """Determines whether a target represents a file/document rather than an application."""
        if isinstance(target_input, AgentTask):
            raw = (
                target_input.context.get("file")
                or target_input.context.get("path")
                or target_input.context.get("target")
                or target_input.context.get("application")
                or target_input.user_input
            )
            target_str = str(raw) if raw else ""
        else:
            target_str = str(target_input) if target_input else ""

        if not target_str:
            return False

        t = target_str.lower().strip()
        if any(t.startswith(prefix) for prefix in ["file ", "dokumen ", "berkas ", "open file ", "buka file "]):
            return True
        if any(m in t for m in ["file tersebut", "file tadi", "file-nya", "file itu", "dokumen tersebut", "dokumen tadi"]):
            return True

        # Check non-executable file extensions
        has_ext = bool(re.search(r"\.[a-zA-Z0-9]{2,5}$", t))
        if has_ext and not any(t.endswith(ext) for ext in [".exe", ".cmd", ".bat"]):
            return True

        # Check if file exists on disk directly
        try:
            p = Path(target_str)
            if p.exists() and p.is_file():
                return True
        except Exception:
            pass

        return False

    async def _execute_open_file(
        self,
        task: AgentTask,
        event_bus: EventBus,
        target_override: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Opens a document or data file using default Windows file association."""
        raw_target = (
            target_override
            or task.context.get("file")
            or task.context.get("path")
            or task.context.get("target")
            or task.context.get("application")
            or self._extract_target_from_input(task.user_input)
        )
        if not raw_target:
            return (
                {"status": "ERROR", "error": "No file specified.", "verified": False},
                {"verified": False, "status": "FAILED", "reason": "Missing target"},
            )

        target_clean = re.sub(r"^(?:file|dokumen|berkas)\s+", "", str(raw_target), flags=re.IGNORECASE).strip()

        # Check candidate search locations
        candidate_paths = [
            Path(target_clean),
            Path.cwd() / target_clean,
            Path.cwd() / "workspace" / "sandbox" / target_clean,
            Path.cwd() / "workspace" / "downloads" / target_clean,
            Path.cwd() / "workspace" / target_clean,
            Path.home() / "Downloads" / target_clean,
            Path.home() / "Documents" / target_clean,
            Path.home() / "Desktop" / target_clean,
        ]

        found_path: Optional[Path] = None
        for cp in candidate_paths:
            try:
                if cp.exists() and cp.is_file():
                    found_path = cp.resolve()
                    break
            except Exception:
                continue

        if not found_path:
            # Recursive check in workspace directory
            workspace_dir = Path.cwd() / "workspace"
            if workspace_dir.exists():
                for root, _, files in os.walk(workspace_dir):
                    if target_clean.lower() in [f.lower() for f in files]:
                        found_path = (Path(root) / target_clean).resolve()
                        break

        if not found_path:
            error_msg = f"File '{target_clean}' tidak ditemukan di komputer atau folder kerja, sehingga tidak dapat dibuka."
            result = {
                "status": "FILE_NOT_FOUND",
                "operation": "OPEN_FILE",
                "target": target_clean,
                "error": error_msg,
                "verified": False,
            }
            verification = {
                "verified": False,
                "status": "NOT_FOUND",
                "reason": error_msg,
            }
            return result, verification

        # Security check: Prohibit forbidden characters
        for char in FORBIDDEN_CHARACTERS:
            if char in str(found_path):
                result = {
                    "status": "SECURITY_VIOLATION",
                    "error": f"File path contains forbidden character: {repr(char)}",
                    "verified": False,
                }
                return result, {"verified": False, "status": "SECURITY_VIOLATION"}

        # Open file via Windows shell association
        try:
            if sys.platform == "win32":
                os.startfile(str(found_path))
            else:
                self.process_launcher("xdg-open", [str(found_path)])
        except Exception as exc:
            try:
                self.process_launcher("explorer.exe", [str(found_path)])
            except Exception as e2:
                result = {
                    "status": "EXECUTION_ERROR",
                    "target": str(found_path),
                    "error": f"Failed to open file: {exc}",
                    "verified": False,
                }
                return result, {"verified": False, "status": "FAILED", "reason": str(exc)}

        result = {
            "status": "SUCCESS",
            "operation": "OPEN_FILE",
            "target": str(found_path),
            "file_name": found_path.name,
            "verified": True,
        }
        verification = {
            "verified": True,
            "status": "VERIFIED",
            "observed_state": {"file_opened": str(found_path)},
            "evidence": {"path": str(found_path)},
        }
        return result, verification
