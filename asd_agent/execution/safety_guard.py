"""
Deterministic Environment-Level Safety Guard
Enforces strict operational boundaries, preventing unauthorized destructive/commit actions
and blocking interactions with non-interactive or invisible elements.
"""

from typing import Tuple, Set
from asd_agent.state.models import Action, FormObservation


class SafetyGuard:
    """Deterministic environment-level safety validator."""

    COMMIT_OPS: Set[str] = {"submit", "pay", "delete", "confirm"}
    SAFE_OPS: Set[str] = {"select", "fill", "toggle", "click", "clear", "check", "uncheck"}

    @classmethod
    def validate_action(
        cls,
        action: Action,
        observation: FormObservation,
        allow_commit: bool = False,
    ) -> Tuple[bool, str]:
        """Validates if action is safe to execute in the current observation."""
        op_lower = action.op.lower()
        target = action.target.strip()

        # 1. Check operation validity
        if op_lower not in cls.SAFE_OPS and op_lower not in cls.COMMIT_OPS:
            return False, f"Unknown action operation: '{action.op}'"

        # 2. Exploratory actions can NEVER be commit operations
        is_commit = (
            op_lower in cls.COMMIT_OPS
            or "submit" in target.lower()
            or "pay" in target.lower()
            or "delete" in target.lower()
        )

        if action.action_type == "exploration" and is_commit:
            return False, f"Exploratory action cannot target commit operation: '{action.op}' on '{target}'"

        # 3. If action is commit, verify authorization
        if is_commit and not allow_commit:
            return False, f"Commit action '{action.op}' on '{target}' blocked: allow_commit is False."

        # 4. If action targets a specific form field, verify visibility and interactability
        # Check by ID or selector
        clean_fid = target.lstrip("#")
        field = observation.fields.get(clean_fid)

        if field is not None:
            if not field.visible:
                return False, f"Target field '{clean_fid}' is not visible in current observation."
            if not field.enabled:
                return False, f"Target field '{clean_fid}' is disabled."

            # Dropdown value validity
            if op_lower == "select" and field.options and action.value:
                if action.value not in field.options:
                    return False, f"Value '{action.value}' not in available options for '{clean_fid}': {field.options}"

        return True, "Action approved by SafetyGuard."
