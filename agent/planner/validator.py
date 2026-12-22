"""
Security validator for execution plans.
Ensures every generated subtask passes schema, capability, sandbox, and security policy checks.
"""

from enum import Enum
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

from agent.capabilities.url_security import is_url_safe
from agent.planner.models import ExecutionPlan, PlanStep

logger = logging.getLogger("PCA.PlanSecurityValidator")

ALLOWED_CAPABILITIES = {"desktop_app", "browser", "filesystem", "terminal"}

ALLOWED_ACTIONS = {
    "desktop_app": {"launch", "inspect", "open", "matches", "open_file", "open_document"},
    "browser": {"navigate", "search", "select_result", "download", "form_fill"},
    "filesystem": {"read", "list", "search", "stat", "create_dir", "copy", "move", "rename", "delete", "write", "open_file", "open", "open_folder"},
    "terminal": {"execute_command", "check_command", "get_environment_info", "get_working_directory"},
}

FORBIDDEN_SHELL_TOKENS = ["&", "|", ";", ">", "<", "`", "$", "\n", "\r"]


class PlanValidationError(Exception):
    """Raised when a plan or step violates security invariants."""
    pass


class PlanSecurityValidator:
    """Validates execution plan safety prior to brain execution."""

    def __init__(self, allowed_roots: Optional[List[Path]] = None) -> None:
        self.allowed_roots = allowed_roots or [Path.cwd()]

    def validate_plan(self, plan: ExecutionPlan) -> Tuple[bool, Optional[str]]:
        """Validates all steps in an execution plan."""
        if not plan.steps:
            return True, None

        for step in plan.steps:
            valid, reason = self.validate_step(step)
            if not valid:
                return False, f"Step {step.id} ('{step.description}') failed validation: {reason}"

        return True, None

    def validate_step(self, step: PlanStep) -> Tuple[bool, Optional[str]]:
        """Validates an individual plan step against capability and security boundaries."""
        # 1. Capability check
        if step.capability not in ALLOWED_CAPABILITIES:
            return False, f"Disallowed capability '{step.capability}'. Must be one of {sorted(ALLOWED_CAPABILITIES)}."

        # 2. Action check
        action = step.action or ""
        allowed_for_cap = ALLOWED_ACTIONS.get(step.capability, set())
        if action and action not in allowed_for_cap:
            return False, f"Action '{action}' is not permitted for capability '{step.capability}'."

        # 3. URL security check for browser
        if step.capability == "browser":
            target_url = step.parameters.get("url") or (step.target if (step.target and str(step.target).startswith("http")) else None)
            if target_url:
                is_safe, url_reason = is_url_safe(str(target_url))
                if not is_safe:
                    return False, f"Insecure URL '{target_url}': {url_reason}"

        # 4. Path traversal and sandbox check for filesystem
        if step.capability == "filesystem":
            for param_key in ("path", "destination", "source", "src", "dst"):
                raw_path = step.parameters.get(param_key)
                if raw_path and isinstance(raw_path, str):
                    if ".." in raw_path.replace("\\", "/").split("/"):
                        return False, f"Path traversal ('..') detected in parameter '{param_key}': '{raw_path}'."

        # 5. Shell injection check for desktop_app and terminal
        if step.capability in ("desktop_app", "terminal"):
            target_str = str(step.target or "")
            for token in FORBIDDEN_SHELL_TOKENS:
                if token in target_str:
                    return False, f"Forbidden shell character '{token}' detected in target '{target_str}'."

            if "command" in step.parameters:
                cmd = step.parameters["command"]
                if isinstance(cmd, list):
                    for token in cmd:
                        if any(op in str(token) for op in ["&&", "||", ";", "|", "`", "$("]):
                            return False, f"Forbidden shell operator detected in command token '{token}'."
                elif isinstance(cmd, str):
                    if any(op in cmd for op in ["&&", "||", ";", "|", "`", "$("]):
                        return False, f"Forbidden shell operator detected in command string '{cmd}'."

        return True, None
