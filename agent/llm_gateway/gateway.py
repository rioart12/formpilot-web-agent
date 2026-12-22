"""
LLM Gateway for PCA.
Acts as the single unified interface between PersonalBrain / Planner and LLM providers.
Enforces 5-stage strict contract validation, privacy firewall, and graceful deterministic fallback.
"""

from dataclasses import dataclass
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from agent.llm_gateway.models import (
    LLMPlanOutput,
    LLMRequest,
    LLMResponse,
    LLMRuntimeMode,
    LLMSubtaskSpec,
)
from agent.llm_gateway.privacy import PrivacyFirewall
from agent.llm_gateway.providers.base import BaseLLMProvider
from agent.llm_gateway.providers.local_transformers import LocalTransformersProvider
from agent.llm_gateway.providers.remote_http import RemoteHTTPProvider

logger = logging.getLogger("PCA.LLMGateway")


@dataclass
class ValidationResult:
    is_valid: bool
    stage: str
    error: Optional[str] = None


class GatewayContractValidator:
    """
    5-Stage Contract Validation Pipeline for all LLM plan outputs:
    Stage 1: JSON Schema Validation
    Stage 2: CanonicalTask Structural Alignment
    Stage 3: Plan Step Dependency Validation (DAG check)
    Stage 4: Capability & Action Grounding
    Stage 5: Security & Privacy Quarantine
    """

    ALLOWED_CAPABILITIES = {"desktop_app", "browser", "filesystem", "terminal"}
    ALLOWED_ACTIONS = {
        "desktop_app": {"launch", "open", "close", "focus"},
        "browser": {"navigate", "search", "download", "extract_text", "click", "fill_form", "close"},
        "filesystem": {"read", "write", "create_dir", "delete", "move", "copy", "rename", "list_dir", "search", "open_file", "open_folder"},
        "terminal": {"execute_command", "check"},
    }

    FORBIDDEN_PATH_PATTERNS = [
        re.compile(r"[a-zA-Z]:\\(?:Windows|Program Files|Program Files \(x86\))", re.IGNORECASE),
        re.compile(r"[a-zA-Z]:\\Users\\[^\\]+\\(?:\.ssh|\.aws|\.gnupg|\.azure)", re.IGNORECASE),
    ]

    FORBIDDEN_KEY_PATTERNS = [
        re.compile(r"(?i)(?:bearer\s+[a-zA-Z0-9_\-\.]{16,})"),
        re.compile(r"(?i)(?:sk-[a-zA-Z0-9]{20,})"),
        re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
    ]

    @classmethod
    def validate(cls, plan: LLMPlanOutput) -> ValidationResult:
        """Executes all 5 validation stages sequentially."""
        # Stage 1: JSON Schema Validation
        s1 = cls._validate_stage_1_schema(plan)
        if not s1.is_valid:
            return s1

        # Stage 2: CanonicalTask Structural Alignment
        s2 = cls._validate_stage_2_structure(plan)
        if not s2.is_valid:
            return s2

        # Stage 3: Plan Step Dependency Validation (DAG check)
        s3 = cls._validate_stage_3_dependencies(plan)
        if not s3.is_valid:
            return s3

        # Stage 4: Capability & Action Grounding
        s4 = cls._validate_stage_4_grounding(plan)
        if not s4.is_valid:
            return s4

        # Stage 5: Security & Privacy Quarantine
        s5 = cls._validate_stage_5_security(plan)
        if not s5.is_valid:
            return s5

        return ValidationResult(is_valid=True, stage="all_passed")

    @classmethod
    def _validate_stage_1_schema(cls, plan: LLMPlanOutput) -> ValidationResult:
        if not plan:
            return ValidationResult(is_valid=False, stage="stage_1_schema", error="Empty plan object")
        if not isinstance(plan.user_goal, str):
            return ValidationResult(is_valid=False, stage="stage_1_schema", error="user_goal must be a string")
        if not isinstance(plan.requested_actions, list):
            return ValidationResult(is_valid=False, stage="stage_1_schema", error="requested_actions must be a list")
        if not isinstance(plan.subtasks, list):
            return ValidationResult(is_valid=False, stage="stage_1_schema", error="subtasks must be a list")
        return ValidationResult(is_valid=True, stage="stage_1_schema")

    @classmethod
    def _validate_stage_2_structure(cls, plan: LLMPlanOutput) -> ValidationResult:
        if not plan.subtasks:
            return ValidationResult(is_valid=False, stage="stage_2_structure", error="Plan has no subtasks")

        seen_ids = set()
        for s in plan.subtasks:
            if not isinstance(s.id, int) or s.id <= 0:
                return ValidationResult(is_valid=False, stage="stage_2_structure", error=f"Invalid subtask ID: {s.id}")
            if s.id in seen_ids:
                return ValidationResult(is_valid=False, stage="stage_2_structure", error=f"Duplicate subtask ID: {s.id}")
            seen_ids.add(s.id)

            if not s.capability or not isinstance(s.capability, str):
                return ValidationResult(is_valid=False, stage="stage_2_structure", error=f"Subtask {s.id} missing capability")
            if not s.action or not isinstance(s.action, str):
                return ValidationResult(is_valid=False, stage="stage_2_structure", error=f"Subtask {s.id} missing action")

        return ValidationResult(is_valid=True, stage="stage_2_structure")

    @classmethod
    def _validate_stage_3_dependencies(cls, plan: LLMPlanOutput) -> ValidationResult:
        prior_ids = set()
        for s in plan.subtasks:
            for dep in s.depends_on:
                if dep not in prior_ids:
                    return ValidationResult(
                        is_valid=False,
                        stage="stage_3_dependencies",
                        error=f"Subtask {s.id} references invalid or forward dependency ID {dep}",
                    )
            prior_ids.add(s.id)
        return ValidationResult(is_valid=True, stage="stage_3_dependencies")

    @classmethod
    def _validate_stage_4_grounding(cls, plan: LLMPlanOutput) -> ValidationResult:
        for s in plan.subtasks:
            cap = s.capability.strip().lower()
            if cap not in cls.ALLOWED_CAPABILITIES:
                return ValidationResult(
                    is_valid=False,
                    stage="stage_4_grounding",
                    error=f"Subtask {s.id} specifies unknown capability: '{cap}'",
                )
            act = s.action.strip().lower()
            allowed_for_cap = cls.ALLOWED_ACTIONS.get(cap, set())
            if act not in allowed_for_cap:
                return ValidationResult(
                    is_valid=False,
                    stage="stage_4_grounding",
                    error=f"Subtask {s.id} specifies unknown action '{act}' for capability '{cap}'",
                )
        return ValidationResult(is_valid=True, stage="stage_4_grounding")

    @classmethod
    def _validate_stage_5_security(cls, plan: LLMPlanOutput) -> ValidationResult:
        for s in plan.subtasks:
            serialized_params = json.dumps(s.parameters)
            check_text = f"{s.target or ''} {serialized_params}"

            for pattern in cls.FORBIDDEN_PATH_PATTERNS:
                if pattern.search(check_text):
                    return ValidationResult(
                        is_valid=False,
                        stage="stage_5_security",
                        error=f"Subtask {s.id} targets forbidden system or credential directory",
                    )

            for pattern in cls.FORBIDDEN_KEY_PATTERNS:
                if pattern.search(check_text):
                    return ValidationResult(
                        is_valid=False,
                        stage="stage_5_security",
                        error=f"Subtask {s.id} contains exposed secret credentials",
                    )

        return ValidationResult(is_valid=True, stage="stage_5_security")


class LLMGateway:
    """
    Gateway coordinating remote, local, and disabled LLM execution modes.
    Ensures safe fallbacks and validates output contracts.
    """

    def __init__(
        self,
        mode: Optional[LLMRuntimeMode] = None,
        remote_provider: Optional[RemoteHTTPProvider] = None,
        local_provider: Optional[LocalTransformersProvider] = None,
    ) -> None:
        env_mode_str = os.environ.get("PCA_LLM_RUNTIME", "remote").strip().lower()
        if mode is not None:
            self.mode = mode
        elif env_mode_str in ("remote", "local", "disabled"):
            self.mode = LLMRuntimeMode(env_mode_str)
        else:
            self.mode = LLMRuntimeMode.REMOTE

        self.remote_provider = remote_provider or RemoteHTTPProvider()
        self.local_provider = local_provider or LocalTransformersProvider()
        self.total_invocations = 0
        self.validation_failures = 0

    def get_active_provider(self) -> Optional[BaseLLMProvider]:
        if self.mode == LLMRuntimeMode.REMOTE:
            return self.remote_provider
        elif self.mode == LLMRuntimeMode.LOCAL:
            return self.local_provider
        return None

    def is_available(self) -> bool:
        """Returns True if the active provider is ready to handle requests."""
        provider = self.get_active_provider()
        return bool(provider and provider.is_available())

    async def plan_task(self, request: LLMRequest) -> LLMResponse:
        """
        Coordinates plan generation and applies the 5-stage validation contract.
        """
        self.total_invocations += 1

        if self.mode == LLMRuntimeMode.DISABLED:
            return LLMResponse(
                success=False,
                error="LLM Gateway runtime mode is DISABLED.",
                provider="none",
                latency_ms=0.0,
            )

        provider = self.get_active_provider()
        if not provider or not provider.is_available():
            error_reason = (
                f"Active provider '{self.mode.value}' is unavailable or not configured."
            )
            logger.info("LLM Gateway falling back: %s", error_reason)
            return LLMResponse(
                success=False,
                error=error_reason,
                provider=self.mode.value,
                latency_ms=0.0,
            )

        # Dispatch to provider
        response = await provider.generate_plan(request)
        if not response.success or not response.plan:
            return response

        # Run 5-stage contract validation
        val_res = GatewayContractValidator.validate(response.plan)
        if not val_res.is_valid:
            self.validation_failures += 1
            logger.warning(
                "LLM Plan failed validation at %s: %s",
                val_res.stage,
                val_res.error,
            )
            return LLMResponse(
                success=False,
                error=f"Plan validation failed ({val_res.stage}): {val_res.error}",
                provider=provider.name,
                latency_ms=response.latency_ms,
            )

        return response

    def get_status(self) -> Dict[str, Any]:
        """Returns comprehensive diagnostic telemetry."""
        return {
            "mode": self.mode.value,
            "available": self.is_available(),
            "total_invocations": self.total_invocations,
            "validation_failures": self.validation_failures,
            "remote_provider": self.remote_provider.get_status(),
            "local_provider": self.local_provider.get_status(),
        }
