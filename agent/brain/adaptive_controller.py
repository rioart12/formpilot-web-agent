"""
AdaptiveController: Deterministic decision, recovery, and replanning engine for PersonalBrain.

Core Invariant:
"MODEL REASONING IS A HYPOTHESIS. EXTERNAL STATE IS EVIDENCE."
Never treat planned actions or process returns as proof of success without verified external state.

Adaptive Decisions:
- ACT: Execute the current ready subgoal.
- ASK: Stop and request explicit user clarification (for ambiguous intent) or confirmation (for elevated risk).
- VERIFY: Inspect external ground truth post-execution.
- RETRY: Safely retry a bounded recoverable failure.
- REPLAN: Invalidate stale plan and generate alternative subgoals when external state diverges.
- STOP: Terminate on verified completion, blocked capability, or exhausted limits.

Strict Priority Order:
1. Current explicit user instruction
2. Safety constraints
3. Verified current state
4. Confirmed User Model knowledge
5. Relevant Experience
6. Default behavior
"""

import logging
import re
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field

from agent.brain.models import (
    AgentTask,
    SubGoal,
    SubGoalStatus,
    TaskStatus,
    VerificationResult,
    VerificationStatus,
)

logger = logging.getLogger("PCA.AdaptiveController")

# Bounded execution limits
DEFAULT_MAX_RETRIES = 2
DEFAULT_MAX_REPLANS = 3
DEFAULT_MAX_ACTIONS = 20


class NextAction(str, Enum):
    """Deterministic next step chosen by the AdaptiveController."""
    ACT = "ACT"
    ASK = "ASK"
    VERIFY = "VERIFY"
    RETRY = "RETRY"
    REPLAN = "REPLAN"
    STOP = "STOP"


class FailureClass(str, Enum):
    """Categorization of execution or verification failures."""
    RECOVERABLE = "RECOVERABLE"
    AMBIGUOUS = "AMBIGUOUS"
    PERMISSION = "PERMISSION"
    INVALID_INPUT = "INVALID_INPUT"
    POLICY_BLOCKED = "POLICY_BLOCKED"
    CAPABILITY_UNAVAILABLE = "CAPABILITY_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    EXTERNAL_STATE_CHANGED = "EXTERNAL_STATE_CHANGED"
    IRREVERSIBLE_RISK = "IRREVERSIBLE_RISK"
    UNKNOWN = "UNKNOWN"


class DecisionState(BaseModel):
    """
    Structured snapshot passed to AdaptiveController to make a deterministic decision.
    """
    task_id: str
    user_input: str
    current_plan: List[SubGoal] = Field(default_factory=list)
    current_subgoal_index: int = 0
    selected_capability: Optional[str] = None
    last_action_result: Optional[Dict[str, Any]] = None
    last_verification: Optional[VerificationResult] = None
    risk_level: Optional[str] = None
    retry_count: int = 0
    replan_count: int = 0
    action_count: int = 0
    previous_failures: List[Dict[str, Any]] = Field(default_factory=list)
    available_capabilities: List[str] = Field(default_factory=list)
    user_knowledge: List[Dict[str, Any]] = Field(default_factory=list)
    relevant_experiences: List[Dict[str, Any]] = Field(default_factory=list)
    ambiguity_detected: bool = False
    ambiguity_options: List[str] = Field(default_factory=list)
    confirmation_required: bool = False
    external_state_changed: bool = False


class AdaptiveDecision(BaseModel):
    """
    Deterministic output from the AdaptiveController.
    """
    action: NextAction
    reason: str
    target_subgoal: Optional[SubGoal] = None
    clarification_request: Optional[Dict[str, Any]] = None
    confirmation_request: Optional[Dict[str, Any]] = None
    replan_strategy: Optional[str] = None
    stop_reason: Optional[str] = None
    stop_status: Optional[TaskStatus] = None


def resolve_preference(
    key: str,
    user_input: str,
    user_knowledge: List[Dict[str, Any]],
    relevant_experiences: List[Dict[str, Any]],
    default_value: Any = None,
) -> Tuple[Any, str]:
    """
    Resolves preferences or configuration parameters using the strict 6-tier priority hierarchy:
    1. Explicit current user instruction
    2. Safety constraints
    3. Verified current state
    4. Confirmed User Model knowledge
    5. Relevant Experience
    6. Default behavior

    Returns: (resolved_value, priority_source)
    """
    # 1. Explicit current user instruction
    lower_input = user_input.lower()
    # Check preposition match for destinations/folders/paths
    match_dest = re.search(r"(?:into|to|in)\s+([A-Za-z0-9_\-/]+)", user_input, re.IGNORECASE)
    if match_dest and key in ("destination", "target_dir", "path", "folder"):
        return match_dest.group(1).rstrip("/"), "EXPLICIT_USER_INSTRUCTION"

    # General key matching (e.g. format: json, mode: safe, dest = archive)
    match_general = re.search(rf"\b{key}\s*[:=]\s*([A-Za-z0-9_\-/]+)", user_input, re.IGNORECASE)
    if match_general:
        return match_general.group(1), "EXPLICIT_USER_INSTRUCTION"

    # 4. Confirmed User Model knowledge
    for item in user_knowledge:
        if item.get("key") == key or item.get("category") == "PREFERENCE":
            if item.get("key") == key:
                return item.get("value"), "CONFIRMED_USER_MODEL"

    # 5. Relevant Experience
    for exp in relevant_experiences:
        lessons = exp.get("lessons", [])
        for lesson in lessons:
            is_dest_key = key in ("destination", "target_dir", "path", "folder")
            if key in lesson.lower() or (is_dest_key and any(w in lesson.lower() for w in ["to ", "into ", "in "])):
                match_exp = re.search(r"(?:into|to|in)\s+([A-Za-z0-9_\-/]+)", lesson, re.IGNORECASE)
                if match_exp:
                    return match_exp.group(1).rstrip("/"), "RELEVANT_EXPERIENCE"
                match_exp_gen = re.search(rf"\b{key}\s*[:=]\s*([A-Za-z0-9_\-/]+)", lesson, re.IGNORECASE)
                if match_exp_gen:
                    return match_exp_gen.group(1), "RELEVANT_EXPERIENCE"

    # 6. Default behavior
    return default_value, "DEFAULT"


def classify_failure(state: DecisionState) -> FailureClass:
    """
    Deterministically maps action results and verification evidence to FailureClass.
    """
    res = state.last_action_result or {}
    ver = state.last_verification

    # Check for ambiguity
    if state.ambiguity_detected:
        return FailureClass.AMBIGUOUS

    # Check for confirmation requirement or irreversible risk
    if (
        res.get("status") == "CONFIRMATION_REQUIRED"
        or state.confirmation_required
    ):
        return FailureClass.IRREVERSIBLE_RISK

    # Check for policy violation or unsafe command
    status_val = res.get("status")
    if status_val in ("POLICY_VIOLATION", "UNSAFE_COMMAND", "WORKING_DIRECTORY_OUTSIDE_SANDBOX"):
        return FailureClass.POLICY_BLOCKED

    # Check for permission denied or permission required
    if status_val in ("PERMISSION_DENIED", "PERMISSION_REQUIRED"):
        return FailureClass.PERMISSION

    # Check for timeout
    if status_val == "TIMEOUT" or res.get("timed_out") is True:
        return FailureClass.TIMEOUT

    # Check for external state change (e.g. path not found on move or external divergence)
    if (
        state.external_state_changed
        or status_val == "PATH_NOT_FOUND"
        or (ver and ver.status == VerificationStatus.MISMATCH)
    ):
        return FailureClass.EXTERNAL_STATE_CHANGED

    # Non-zero exit code or operation failure without policy block
    if res.get("exit_code") not in (None, 0) or status_val == "FAILED":
        return FailureClass.RECOVERABLE

    return FailureClass.UNKNOWN


class AdaptiveController:
    """
    Central deterministic decision engine enforcing the 9 Core Decision Rules.
    """

    def __init__(
        self,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_replans: int = DEFAULT_MAX_REPLANS,
        max_actions: int = DEFAULT_MAX_ACTIONS,
    ) -> None:
        self.max_retries = max_retries
        self.max_replans = max_replans
        self.max_actions = max_actions

    def decide(self, state: DecisionState) -> AdaptiveDecision:
        """
        Calculates the next deterministic action given the current execution state.
        """
        # 1. Termination limit checks (Section 15: No Infinite Loops)
        if state.action_count >= self.max_actions:
            return AdaptiveDecision(
                action=NextAction.STOP,
                reason=f"Action limit reached ({self.max_actions} actions). Stopping to guarantee termination.",
                stop_reason="EXECUTION_LIMIT_REACHED",
                stop_status=TaskStatus.FAILED,
            )

        if state.replan_count > self.max_replans:
            return AdaptiveDecision(
                action=NextAction.STOP,
                reason=f"Replan limit reached ({self.max_replans} replans). Stopping to prevent infinite loops.",
                stop_reason="EXECUTION_LIMIT_REACHED",
                stop_status=TaskStatus.FAILED,
            )

        # 2. Rule G  -  CAPABILITY UNAVAILABLE
        if state.selected_capability and state.available_capabilities:
            if state.selected_capability not in state.available_capabilities:
                return AdaptiveDecision(
                    action=NextAction.STOP,
                    reason=f"Selected capability '{state.selected_capability}' is unavailable.",
                    stop_reason="CAPABILITY_UNAVAILABLE",
                    stop_status=TaskStatus.BLOCKED,
                )

        # 3. Rule E  -  AMBIGUITY
        if state.ambiguity_detected:
            return AdaptiveDecision(
                action=NextAction.ASK,
                reason="Unresolved user intent detected with multiple valid choices.",
                clarification_request={
                    "status": "AWAITING_USER",
                    "type": "CLARIFICATION",
                    "question": "Multiple valid destinations found. Which destination folder should be used?",
                    "options": state.ambiguity_options,
                },
            )

        # 4. Rule F  -  HIGH / IRREVERSIBLE RISK
        if state.confirmation_required or state.risk_level == "IRREVERSIBLE":
            return AdaptiveDecision(
                action=NextAction.ASK,
                reason="Action flagged as IRREVERSIBLE risk requiring explicit user confirmation.",
                confirmation_request={
                    "status": "AWAITING_USER",
                    "type": "CONFIRMATION",
                    "message": "Destructive or irreversible operation requested. Explicit confirmation required.",
                    "risk": state.risk_level or "IRREVERSIBLE",
                },
            )

        # 5. Pre-Execution check: Ready to ACT on current plan subgoal
        if state.last_action_result is None:
            if not state.current_plan:
                return AdaptiveDecision(
                    action=NextAction.STOP,
                    reason="No executable plan could be constructed for the task.",
                    stop_reason="NO_VALID_PLAN",
                    stop_status=TaskStatus.FAILED,
                )

            current_subgoal = state.current_plan[state.current_subgoal_index]
            return AdaptiveDecision(
                action=NextAction.ACT,
                reason=f"Ready to execute subgoal {state.current_subgoal_index + 1}/{len(state.current_plan)}: {current_subgoal.description}",
                target_subgoal=current_subgoal,
            )

        # 6. Rule B  -  VERIFICATION REQUIRED
        if state.last_action_result is not None and state.last_verification is None:
            return AdaptiveDecision(
                action=NextAction.VERIFY,
                reason="Action executed; external state observation required to verify ground truth.",
            )

        # 7. Post-Verification checks
        if state.last_verification is not None:
            ver = state.last_verification

            # Rule A  -  VERIFIED SUCCESS
            if ver.verified:
                # Check if remaining subgoals exist
                next_index = state.current_subgoal_index + 1
                if next_index < len(state.current_plan):
                    next_subgoal = state.current_plan[next_index]
                    return AdaptiveDecision(
                        action=NextAction.ACT,
                        reason=f"Subgoal verified. Advancing to next subgoal ({next_index + 1}/{len(state.current_plan)}): {next_subgoal.description}",
                        target_subgoal=next_subgoal,
                    )
                else:
                    return AdaptiveDecision(
                        action=NextAction.STOP,
                        reason="All plan subgoals verified against external ground truth.",
                        stop_reason="SUCCESS",
                        stop_status=TaskStatus.COMPLETED,
                    )

            # Verification did not confirm success -> Failure handling
            failure_cls = classify_failure(state)

            # Rule I  -  EXTERNAL STATE CHANGED
            if failure_cls == FailureClass.EXTERNAL_STATE_CHANGED:
                if state.replan_count < self.max_replans:
                    return AdaptiveDecision(
                        action=NextAction.REPLAN,
                        reason="External state differs from expected precondition. Invalidating plan and replanning.",
                        replan_strategy="REPLAN_EXTERNAL_STATE_CHANGED",
                    )
                else:
                    return AdaptiveDecision(
                        action=NextAction.STOP,
                        reason="Replan limit reached after repeated external state divergence.",
                        stop_reason="EXECUTION_LIMIT_REACHED",
                        stop_status=TaskStatus.FAILED,
                    )

            # Rule C & D  -  RECOVERABLE FAILURE / RETRY EXHAUSTED
            if failure_cls in (FailureClass.RECOVERABLE, FailureClass.TIMEOUT):
                if state.retry_count < self.max_retries:
                    current_subgoal = state.current_plan[state.current_subgoal_index]
                    return AdaptiveDecision(
                        action=NextAction.RETRY,
                        reason=f"Recoverable failure on attempt {state.retry_count + 1}/{self.max_retries}. Retrying action.",
                        target_subgoal=current_subgoal,
                    )
                else:
                    # Retry exhausted -> Replan if possible, else STOP
                    if state.replan_count < self.max_replans:
                        return AdaptiveDecision(
                            action=NextAction.REPLAN,
                            reason=f"Retry limit ({self.max_retries}) exhausted for subgoal. Attempting replan with alternative strategy.",
                            replan_strategy="REPLAN_AFTER_RETRY_EXHAUSTED",
                        )
                    else:
                        return AdaptiveDecision(
                            action=NextAction.STOP,
                            reason=f"All {self.max_retries} retries and {self.max_replans} replans exhausted.",
                            stop_reason="RETRY_EXHAUSTED",
                            stop_status=TaskStatus.FAILED,
                        )

            # Rule F  -  IRREVERSIBLE RISK
            if failure_cls == FailureClass.IRREVERSIBLE_RISK:
                return AdaptiveDecision(
                    action=NextAction.ASK,
                    reason="Irreversible or high risk action stopped awaiting explicit user confirmation.",
                    confirmation_request={
                        "status": "AWAITING_USER",
                        "type": "CONFIRMATION",
                        "message": "Action halted due to irreversible risk. Confirmation required.",
                    },
                )

            # Policy or Permission blocks -> Do not blind retry
            if failure_cls in (FailureClass.POLICY_BLOCKED, FailureClass.PERMISSION):
                return AdaptiveDecision(
                    action=NextAction.STOP,
                    reason=f"Action blocked by policy or permissions ({failure_cls.value}). No blind retries permitted.",
                    stop_reason=failure_cls.value,
                    stop_status=TaskStatus.FAILED,
                )

            # Fallback unknown failure
            return AdaptiveDecision(
                action=NextAction.STOP,
                reason="Unrecoverable action failure without viable recovery path.",
                stop_reason="UNKNOWN_FAILURE",
                stop_status=TaskStatus.FAILED,
            )

        return AdaptiveDecision(
            action=NextAction.STOP,
            reason="Unrecognized decision state.",
            stop_reason="INVALID_STATE",
            stop_status=TaskStatus.FAILED,
        )

    def replan(
        self,
        task: AgentTask,
        failed_subgoal: SubGoal,
        state: DecisionState,
        workspace_root: Optional[Path] = None,
    ) -> List[SubGoal]:
        """
        Generates a new plan when external state has diverged or an action failed.
        Does NOT simply rerun the failed action; creates corrective precursor actions.
        """
        new_subgoals: List[SubGoal] = []

        # Strategy 1: Missing destination directory during MOVE or COPY
        if failed_subgoal.action in ("move", "copy", "move_file", "copy_file"):
            p_map = getattr(failed_subgoal, "params", None) or getattr(failed_subgoal, "parameters", {}) or {}
            dest = p_map.get("destination") or p_map.get("dst")
            src = p_map.get("path") or p_map.get("src") or p_map.get("source")
            err = str((state.last_action_result or {}).get("error", "")).lower()

            # If the source file itself was missing, creating a destination won't help
            if "source path not found" in err or "source not found" in err:
                logger.warning("Replanning halted: Source path '%s' does not exist.", src)
                return []

            if dest and src:
                # Precursor action: Create the missing destination directory
                mkdir_subgoal = SubGoal(
                    description=f"Create missing destination directory: {dest}",
                    capability="filesystem",
                    action="create_dir",
                    params={"path": dest},
                    status=SubGoalStatus.PENDING,
                )
                # Rescheduled action: Move to destination after directory exists
                move_subgoal = SubGoal(
                    description=f"Move {src} to newly created directory {dest}",
                    capability="filesystem",
                    action=failed_subgoal.action,
                    params=dict(failed_subgoal.params),
                    status=SubGoalStatus.PENDING,
                )
                new_subgoals.append(mkdir_subgoal)
                new_subgoals.append(move_subgoal)
                logger.info("Replanned move: Inserted CREATE_DIR for missing destination '%s'", dest)
                return new_subgoals

        # Strategy 2: Precondition missing on external state change
        if state.external_state_changed:
            src = failed_subgoal.params.get("path") or failed_subgoal.params.get("src")
            logger.warning("Replanning halted: External resource '%s' no longer exists.", src)
            return []

        # Default fallback replan: empty plan signals no safe alternative
        return []
