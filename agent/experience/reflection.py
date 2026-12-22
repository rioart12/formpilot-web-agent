"""
ReflectionEngine: Deterministic post-task reflection and candidate generation.

Analyzes completed interaction outcomes, user feedback, recovered failures,
and dynamic environment discoveries to distill reusable ExperienceRecord candidates.

Strictly avoids generating experiences for routine, generic, or uninformative tasks.
No LLM required: purely rule-based, explainable, and deterministic.
"""

import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from agent.brain.models import AgentTask, TaskStatus
from agent.experience.models import (
    ExperienceRecord,
    ExperienceScope,
    ExperienceStatus,
    FeedbackType,
    UserFeedback,
)

logger = logging.getLogger("PCA.ReflectionEngine")


class ReflectionEngine:
    """
    Deterministic reflection engine that converts interaction signals
    into reusable candidate experiences.
    """

    @staticmethod
    def derive_task_signature(user_input: str) -> str:
        """
        Derives a normalized task signature from freeform user instruction.
        e.g., 'Organize my research reports' -> 'organize_research_reports'
        """
        clean = re.sub(r"[^\w\s]", "", user_input.lower()).strip()
        tokens = [t for t in clean.split() if t not in {"my", "the", "a", "an", "this", "these", "for", "to", "in", "on", "at"}]
        return "_".join(tokens[:4]) if tokens else "generic_task"

    def reflect(
        self,
        task: AgentTask,
        feedback: Optional[Dict[str, Any]] = None,
    ) -> Optional[ExperienceRecord]:
        """
        Reflect on a completed task and determine if an ExperienceRecord candidate
        should be generated.

        Returns None if the interaction is routine with no reusable learning.
        """
        task_sig = self.derive_task_signature(task.user_input)
        effective_feedback = feedback or task.context.get("user_feedback") or getattr(task, "user_feedback", None)

        # -------------------------------------------------------------------
        # Signal 1: Explicit User Correction (Highest Priority)
        # -------------------------------------------------------------------
        if effective_feedback:
            fb_type = effective_feedback.get("type", "").upper()
            fb_msg = effective_feedback.get("message", "").strip()

            if fb_type == FeedbackType.CORRECTION.value or fb_type == "CORRECTION":
                logger.info("Reflection detected user correction on task %s: %s", task.task_id, fb_msg)

                # Determine scope: if feedback references a specific domain/url, ENVIRONMENT scope, else TASK/USER
                target_url = task.result.get("url") if task.result else None
                scope = ExperienceScope.TASK
                scope_id = None
                if target_url and any(domain_ind in fb_msg.lower() for domain_ind in ["website", "site", "page", "url"]):
                    scope = ExperienceScope.ENVIRONMENT
                    scope_id = urlparse(target_url).netloc or target_url

                lesson = f"User corrected action for '{task.user_input}': {fb_msg}"
                return ExperienceRecord(
                    task_signature=task_sig,
                    task_description=task.user_input,
                    context={"original_task_id": task.task_id, "user_profile": task.context.get("user_profile", {})},
                    actions=task.plan,
                    outcome={"status": task.status.value, "error": task.error},
                    user_feedback=effective_feedback,
                    lessons=[lesson],
                    scope=scope,
                    scope_id=scope_id,
                    confidence=0.85,
                    status=ExperienceStatus.CANDIDATE,
                    source="user_correction",
                    evidence=[f"correction_received: {fb_msg}"],
                )

        # -------------------------------------------------------------------
        # Signal 2: Failure Followed by Successful Recovery
        # -------------------------------------------------------------------
        exec_result = task.result or {}
        has_recovery = (
            exec_result.get("recovered") is True
            or task.context.get("recovery_performed") is True
            or exec_result.get("recovery_attempts", 0) > 0
        )
        if has_recovery and task.status == TaskStatus.COMPLETED:
            recovery_reason = exec_result.get("recovery_reason", "adaptive action sequence")
            logger.info("Reflection detected successful recovery on task %s", task.task_id)
            lesson = f"For '{task_sig}', recover from initial failure by: {recovery_reason}"
            return ExperienceRecord(
                task_signature=task_sig,
                task_description=task.user_input,
                context={"original_task_id": task.task_id},
                actions=task.plan,
                outcome=exec_result,
                lessons=[lesson],
                scope=ExperienceScope.TASK,
                confidence=0.80,
                status=ExperienceStatus.CANDIDATE,
                source="recovery_adaptation",
                evidence=[f"recovered_via: {recovery_reason}"],
            )

        # -------------------------------------------------------------------
        # Signal 3: Environment Quirks / Discovered Rules (e.g. FormPilot ASD)
        # -------------------------------------------------------------------
        confirmed_rules = exec_result.get("confirmed_rules", [])
        if confirmed_rules and len(confirmed_rules) > 0:
            target_url = exec_result.get("target_url") or task.context.get("url") or (task.result.get("url") if task.result else "")
            domain = urlparse(target_url).netloc if target_url else "web_environment"

            rule_lessons = [
                f"On {domain or target_url}: selecting '{r.get('condition_value')}' on '{r.get('source')}' reveals '{r.get('target')}'"
                for r in confirmed_rules
            ]
            logger.info("Reflection detected %d environment dependencies on %s", len(rule_lessons), domain)
            return ExperienceRecord(
                task_signature=task_sig,
                task_description=task.user_input,
                context={"target_url": target_url},
                observations=confirmed_rules,
                outcome=exec_result,
                lessons=rule_lessons,
                scope=ExperienceScope.ENVIRONMENT,
                scope_id=domain or target_url,
                confidence=0.90,
                status=ExperienceStatus.CANDIDATE,
                source="environment_discovery",
                evidence=[f"observed_{len(confirmed_rules)}_dynamic_dependencies"],
            )

        # -------------------------------------------------------------------
        # Routine Successful Task with No Special Signals -> NO EXPERIENCE
        # -------------------------------------------------------------------
        logger.debug("Task %s is routine with no reusable learning signals. Skipping experience generation.", task.task_id)
        return None
