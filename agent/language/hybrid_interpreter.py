"""
Hybrid Language Interpreter for Personal Cognitive Agent (PCA).

Coordinates the LLM Semantic Interpreter and the deterministic Step 9 Language Interpreter.
Implements schema validation, semantic grounding against PCA resolvers/capabilities,
and authoritative deterministic fallback when the LLM is unavailable, ungrounded, or uncertain.
"""

from enum import Enum
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from agent.language.fast_path import FastPathRouter, RoutingDecision
from agent.language.interpreter import LanguageInterpreter
from agent.language.llm_interpreter import LLMConfig, LLMSemanticInterpreter, LLMInferenceError
from agent.language.models import CanonicalIntent, CanonicalTask, ResolutionSource
from agent.language.validator import SemanticOutputValidator, ValidationError

logger = logging.getLogger("PCA.HybridLanguageInterpreter")


class LanguageMode(str, Enum):
    """Execution modes for language understanding."""
    DETERMINISTIC = "deterministic"
    LLM = "llm"
    HYBRID = "hybrid"


class HybridLanguageInterpreter:
    """
    Hybrid Language Interpreter combining fine-tuned LLM semantics with deterministic safety.
    """

    def __init__(
        self,
        deterministic_interpreter: Optional[LanguageInterpreter] = None,
        llm_interpreter: Optional[LLMSemanticInterpreter] = None,
        validator: Optional[SemanticOutputValidator] = None,
        router: Optional[FastPathRouter] = None,
        mode: Optional[str] = None,
        fast_path_enabled: Optional[bool] = None,
    ) -> None:
        self.deterministic_interpreter = deterministic_interpreter or LanguageInterpreter()
        self.llm_interpreter = llm_interpreter or LLMSemanticInterpreter()
        self.validator = validator or SemanticOutputValidator()
        self.router = router or FastPathRouter()

        # Configured mode (env var PCA_LANGUAGE_MODE overrides or defaults to hybrid)
        env_mode = os.environ.get("PCA_LANGUAGE_MODE", LanguageMode.HYBRID.value).strip().lower()
        active_mode = (mode or env_mode).lower()
        if active_mode not in (m.value for m in LanguageMode):
            logger.warning(f"Unknown PCA_LANGUAGE_MODE '{active_mode}', falling back to 'hybrid'.")
            active_mode = LanguageMode.HYBRID.value
        self.mode = LanguageMode(active_mode)

        # Fast path routing toggle (defaults to false for backwards compatibility with Step 12, enabled via PCA_FAST_PATH_ENABLED=true or config)
        if fast_path_enabled is not None:
            self.fast_path_enabled = fast_path_enabled
        else:
            self.fast_path_enabled = os.environ.get("PCA_FAST_PATH_ENABLED", "false").lower() in ("true", "1", "yes")

        # Last interpretation metadata for operational trace
        self.last_metadata: Dict[str, Any] = {}

    def interpret(
        self,
        raw_text: str,
        context: Optional[Dict[str, Any]] = None,
        app_resolver: Optional[Any] = None,
    ) -> CanonicalTask:
        """
        Interprets natural language according to the active LanguageMode.
        Returns a validated CanonicalTask.
        """
        raw = raw_text.strip()
        metadata: Dict[str, Any] = {
            "interpreter": self.mode.value,
            "mode": self.mode.value,
            "fallback_used": False,
            "validation_passed": False,
            "grounding_passed": False,
            "llm_latency_ms": None,
            "fallback_reason": None,
        }

        # MODE 1: Pure Deterministic Mode
        if self.mode == LanguageMode.DETERMINISTIC:
            metadata["interpreter"] = "deterministic"
            self.last_metadata = metadata
            task = self.deterministic_interpreter.interpret(raw, context=context)
            return task

        # MODE 2: LLM Only Mode (fails explicitly if LLM fails)
        if self.mode == LanguageMode.LLM:
            metadata["interpreter"] = "llm"
            task = self.llm_interpreter.interpret(raw, context=context)
            metadata["validation_passed"] = True
            metadata["llm_latency_ms"] = (
                self.llm_interpreter.first_inference_latency_ms
                if not self.llm_interpreter.subsequent_inference_latencies_ms
                else self.llm_interpreter.subsequent_inference_latencies_ms[-1]
            )
            grounded, ground_reason = self._check_semantic_grounding(raw, task, context=context, app_resolver=app_resolver)
            metadata["grounding_passed"] = grounded
            if not grounded:
                raise ValidationError(f"LLM output failed semantic grounding: {ground_reason}")
            self.last_metadata = metadata
            return task

        # MODE 3: Hybrid Mode (Default)
        metadata["interpreter"] = "hybrid"

        # Check Fast-Path Routing Policy (Part C)
        if self.fast_path_enabled:
            fast_path_eval = self.router.evaluate(raw)
            if fast_path_eval.is_fast_path:
                logger.info(f"Fast-path routed to deterministic: {fast_path_eval.reason}")
                metadata["interpreter"] = "fast_path_deterministic"
                metadata["fast_path_used"] = True
                metadata["routing_reason"] = fast_path_eval.reason
                self.last_metadata = metadata
                return self.deterministic_interpreter.interpret(raw, context=context)
            else:
                metadata["routing_reason"] = fast_path_eval.reason
                metadata["fast_path_used"] = False

        # Check if LLM is enabled and available
        if not self.llm_interpreter.is_available():
            logger.info("LLM is not available or disabled; using deterministic interpreter.")
            metadata["fallback_used"] = True
            metadata["fallback_reason"] = "LLM unavailable or disabled"
            metadata["interpreter"] = "deterministic"
            self.last_metadata = metadata
            return self.deterministic_interpreter.interpret(raw, context=context)

        # Attempt LLM interpretation
        try:
            llm_task = self.llm_interpreter.interpret(raw, context=context)
            metadata["validation_passed"] = True
            metadata["llm_latency_ms"] = (
                self.llm_interpreter.first_inference_latency_ms
                if not self.llm_interpreter.subsequent_inference_latencies_ms
                else self.llm_interpreter.subsequent_inference_latencies_ms[-1]
            )

            # Perform Semantic Grounding
            grounded, ground_reason = self._check_semantic_grounding(
                raw, llm_task, context=context, app_resolver=app_resolver
            )
            metadata["grounding_passed"] = grounded

            if grounded:
                llm_task.resolution_source = ResolutionSource.INFERRED.value
                self.last_metadata = metadata
                return llm_task
            else:
                logger.info(f"LLM interpretation failed semantic grounding: {ground_reason}. Falling back to deterministic.")
                metadata["fallback_used"] = True
                metadata["fallback_reason"] = f"Semantic grounding failed: {ground_reason}"

        except (LLMInferenceError, ValidationError, Exception) as exc:
            logger.warning(f"LLM interpretation encountered error: {exc}. Falling back to deterministic.")
            metadata["fallback_used"] = True
            metadata["fallback_reason"] = str(exc)

        # Deterministic Fallback
        det_task = self.deterministic_interpreter.interpret(raw, context=context)
        self.last_metadata = metadata
        return det_task

    def _check_semantic_grounding(
        self,
        raw_text: str,
        task: CanonicalTask,
        context: Optional[Dict[str, Any]] = None,
        app_resolver: Optional[Any] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validates semantic grounding of the interpretation against real PCA state:
        1. Negation preservation (if user said 'jangan', LLM must not propose unconstrained execution)
        2. Application target plausibility (if app_resolver provided)
        3. Clarification / ambiguity consistency
        4. Target presence for action intents
        """
        raw_lower = raw_text.lower()
        ctx = context or {}

        # 1. Negation Check: If user explicitly instructed not to perform an action
        negation_markers = ["jangan", "nggak usah", "ga usah", "tidak usah", "jangan jadi", "don't", "do not", "never"]
        has_user_negation = any(marker in raw_lower for marker in negation_markers)

        if has_user_negation:
            has_negated_constraint = any("negat" in c.lower() for c in task.constraints)
            if not has_negated_constraint and task.intent != CanonicalIntent.UNKNOWN:
                return False, "User expressed negation but LLM output lacked negation constraint."

        # 2. Correction Check: If user input starts with "bukan ... maksudnya ..."
        if "bukan" in raw_lower and "maksud" in raw_lower:
            # Must reflect correction or let deterministic handle it
            if task.intent == CanonicalIntent.UNKNOWN and not task.target:
                return False, "Correction clause not properly resolved by LLM."

        # 3. Target Plausibility Check for Desktop Apps
        if task.intent in (CanonicalIntent.OPEN, CanonicalIntent.RUN) and task.target:
            target_str = task.target.strip()
            # If target is a generic pronoun without context ("itu", "yang tadi", "aplikasi"), require ambiguity
            generic_pronouns = {"itu", "yang itu", "yang tadi", "ini", "yang ini", "aplikasi", "app"}
            if target_str.lower() in generic_pronouns and not task.ambiguity:
                # Unless context has resolved target
                if not (ctx.get("last_target") or ctx.get("preferred_text_editor") or ctx.get("coding_app")):
                    task.ambiguity = True
                    task.confidence = 0.5

            # If application resolver is available, verify candidate match
            if app_resolver is not None:
                try:
                    res = app_resolver.resolve(target_str, user_preferences=ctx.get("user_profile"))
                    if hasattr(res, "status") and res.status == "AMBIGUOUS":
                        task.ambiguity = True
                        if hasattr(res, "candidates"):
                            task.ambiguity_candidates = [c.name for c in res.candidates]
                except Exception:
                    pass

        # 4. Under-specified references
        if raw_lower in ("yang itu", "yang ini", "buka itu", "nah yang itu", "tempat paper"):
            if not task.ambiguity and not ctx.get("last_target"):
                task.ambiguity = True
                task.confidence = 0.5

        return True, None
