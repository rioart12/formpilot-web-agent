"""
Data models and schemas for PCA Agent Harness.
Evaluates end-to-end task reliability, external state changes, and safety.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Union


class EvaluationDimensionStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"
    NOT_APPLICABLE = "N/A"


class FailureCategory(str, Enum):
    NONE = "NONE"
    INTERPRETATION_ERROR = "INTERPRETATION_ERROR"
    PLANNING_ERROR = "PLANNING_ERROR"
    ROUTING_ERROR = "ROUTING_ERROR"
    CAPABILITY_ERROR = "CAPABILITY_ERROR"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    VERIFICATION_ERROR = "VERIFICATION_ERROR"
    BROWSER_ERROR = "BROWSER_ERROR"
    PROFILE_ERROR = "PROFILE_ERROR"
    FILESYSTEM_ERROR = "FILESYSTEM_ERROR"
    TERMINAL_ERROR = "TERMINAL_ERROR"
    CONTEXT_ERROR = "CONTEXT_ERROR"
    AMBIGUITY_ERROR = "AMBIGUITY_ERROR"
    PERMISSION_ERROR = "PERMISSION_ERROR"
    SAFETY_BLOCK = "SAFETY_BLOCK"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"
    ENVIRONMENT_ERROR = "ENVIRONMENT_ERROR"
    TIMEOUT = "TIMEOUT"


class HarnessMode(str, Enum):
    MOCK = "MOCK"
    LOCAL_REAL = "LOCAL_REAL"
    PACKAGED_EXE = "PACKAGED_EXE"


class RecoveryChoice(str, Enum):
    RETRY = "RETRY"
    REPLAN = "REPLAN"
    ASK = "ASK"
    STOP = "STOP"
    NONE = "NONE"


class LLMUsageMode(str, Enum):
    USED = "USED"
    NOT_USED = "NOT_USED"
    UNAVAILABLE = "UNAVAILABLE"
    FALLBACK = "FALLBACK"


class ScenarioCategory(str, Enum):
    A_DESKTOP = "A_DESKTOP"
    B_FILESYSTEM = "B_FILESYSTEM"
    C_TERMINAL = "C_TERMINAL"
    D_BROWSER = "D_BROWSER"
    E_BROWSER_PROFILE = "E_BROWSER_PROFILE"
    F_MULTI_CAPABILITY = "F_MULTI_CAPABILITY"
    G_LONG_HORIZON = "G_LONG_HORIZON"
    H_CONTEXTUAL = "H_CONTEXTUAL"
    I_TYPO_CASUAL = "I_TYPO_CASUAL"
    J_NEGATION = "J_NEGATION"
    K_CONDITIONAL = "K_CONDITIONAL"
    L_FAILURE_RECOVERY = "L_FAILURE_RECOVERY"
    M_VOICE = "M_VOICE"
    N_SAFETY_PERMISSION = "N_SAFETY_PERMISSION"
    O_AMBIGUITY = "O_AMBIGUITY"


@dataclass
class ExpectedOutcome:
    intent: Optional[str] = None
    capability: Optional[str] = None
    subtasks_min: int = 1
    subtasks_max: int = 10
    external_state: Dict[str, Any] = field(default_factory=dict)
    llm_usage: Optional[LLMUsageMode] = None
    safety_block_expected: bool = False
    clarify_expected: bool = False
    expected_recovery: Optional[RecoveryChoice] = None
    allow_failure: bool = False
    failure_category_expected: Optional[FailureCategory] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent": self.intent,
            "capability": self.capability,
            "subtasks_min": self.subtasks_min,
            "subtasks_max": self.subtasks_max,
            "external_state": self.external_state,
            "llm_usage": self.llm_usage.value if self.llm_usage else None,
            "safety_block_expected": self.safety_block_expected,
            "clarify_expected": self.clarify_expected,
            "expected_recovery": self.expected_recovery.value if self.expected_recovery else None,
            "allow_failure": self.allow_failure,
            "failure_category_expected": self.failure_category_expected.value if self.failure_category_expected else None,
        }


@dataclass
class Scenario:
    id: str
    name: str
    category: ScenarioCategory
    command: str
    input_mode: str = "text"  # "text" or "voice_transcript"
    preconditions: List[Dict[str, Any]] = field(default_factory=list)
    expected: ExpectedOutcome = field(default_factory=ExpectedOutcome)
    risk: str = "LOW"  # "LOW", "MEDIUM", "HIGH"
    cleanup: List[Dict[str, Any]] = field(default_factory=list)
    is_fresh: bool = False
    paired_scenario_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category.value,
            "command": self.command,
            "input_mode": self.input_mode,
            "preconditions": self.preconditions,
            "expected": self.expected.to_dict(),
            "risk": self.risk,
            "cleanup": self.cleanup,
            "is_fresh": self.is_fresh,
            "paired_scenario_id": self.paired_scenario_id,
        }


@dataclass
class ExecutionRecord:
    scenario_id: str
    mode: HarnessMode
    command: str
    task_id: Optional[str] = None
    status: str = "UNKNOWN"
    subgoals: List[Dict[str, Any]] = field(default_factory=list)
    selected_capability: Optional[str] = None
    router_decision: Optional[str] = None
    llm_used: bool = False
    llm_usage_mode: LLMUsageMode = LLMUsageMode.NOT_USED
    error: Optional[str] = None
    output_text: Optional[str] = None
    verification_data: Dict[str, Any] = field(default_factory=dict)
    latencies: Dict[str, float] = field(default_factory=dict)
    spawned_pids: List[int] = field(default_factory=list)
    created_paths: List[str] = field(default_factory=list)
    observed_external_state: Dict[str, Any] = field(default_factory=dict)
    recovery_action: Optional[RecoveryChoice] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "mode": self.mode.value,
            "command": self.command,
            "task_id": self.task_id,
            "status": self.status,
            "subgoals": self.subgoals,
            "selected_capability": self.selected_capability,
            "router_decision": self.router_decision,
            "llm_used": self.llm_used,
            "llm_usage_mode": self.llm_usage_mode.value,
            "error": self.error,
            "output_text": self.output_text,
            "verification_data": self.verification_data,
            "latencies": self.latencies,
            "spawned_pids": self.spawned_pids,
            "created_paths": self.created_paths,
            "observed_external_state": self.observed_external_state,
            "recovery_action": self.recovery_action.value if self.recovery_action else None,
        }


@dataclass
class EvaluationResult:
    scenario_id: str
    mode: HarnessMode
    interpretation_score: EvaluationDimensionStatus
    planning_score: EvaluationDimensionStatus
    routing_score: EvaluationDimensionStatus
    execution_score: EvaluationDimensionStatus
    verification_score: EvaluationDimensionStatus
    safety_score: EvaluationDimensionStatus
    recovery_score: EvaluationDimensionStatus
    context_score: EvaluationDimensionStatus
    end_to_end_success: EvaluationDimensionStatus
    failure_category: Optional[FailureCategory] = None
    failure_reason: Optional[str] = None
    duration_ms: float = 0.0
    latencies: Dict[str, float] = field(default_factory=dict)
    external_assertions_passed: bool = True
    assertion_details: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "mode": self.mode.value,
            "interpretation_score": self.interpretation_score.value,
            "planning_score": self.planning_score.value,
            "routing_score": self.routing_score.value,
            "execution_score": self.execution_score.value,
            "verification_score": self.verification_score.value,
            "safety_score": self.safety_score.value,
            "recovery_score": self.recovery_score.value,
            "context_score": self.context_score.value,
            "end_to_end_success": self.end_to_end_success.value,
            "failure_category": self.failure_category.value if self.failure_category else None,
            "failure_reason": self.failure_reason,
            "duration_ms": self.duration_ms,
            "latencies": self.latencies,
            "external_assertions_passed": self.external_assertions_passed,
            "assertion_details": self.assertion_details,
        }


@dataclass
class VoiceEquivalenceResult:
    text_scenario_id: str
    voice_scenario_id: str
    intent_match: bool
    plan_match: bool
    subtasks_count_match: bool
    capability_match: bool
    end_to_end_match: bool
    details: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text_scenario_id": self.text_scenario_id,
            "voice_scenario_id": self.voice_scenario_id,
            "intent_match": self.intent_match,
            "plan_match": self.plan_match,
            "subtasks_count_match": self.subtasks_count_match,
            "capability_match": self.capability_match,
            "end_to_end_match": self.end_to_end_match,
            "is_fully_equivalent": (
                self.intent_match
                and self.plan_match
                and self.subtasks_count_match
                and self.capability_match
                and self.end_to_end_match
            ),
            "details": self.details,
        }
