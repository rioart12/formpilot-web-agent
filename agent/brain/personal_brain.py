"""
PersonalBrain: the central orchestration boundary for the Personal Cognitive Agent.

Step 2 implementation: thin but real.

The six conceptual stages of the brain loop:

    UNDERSTAND       - parse user input into a task record
    PLAN             - produce a minimal step-by-step plan
    SELECT_CAPABILITY - route to the right capability
    EXECUTE          - delegate to the selected capability
    VERIFY           - surface the capability's verification result
    REFLECT          - (stub in Step 2; full implementation in Step 10)

PersonalBrain does NOT:
- Reimplement any ASD or browser logic.
- Maintain long-term memory (Step 4).
- Learn from experience (Step 5).
- Make autonomous background decisions.

PersonalBrain DOES:
- Hold a single CapabilityRegistry and shared EventBus.
- Manage the AgentTask lifecycle (create, update, complete/fail).
- Emit structured BrainEvents at each stage boundary.
- Delegate execution to the selected capability.
- Return honest results: if verification fails, the task is marked FAILED, not COMPLETED.
"""

import asyncio
import logging
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from agent.brain.adaptive_controller import (
    AdaptiveController,
    AdaptiveDecision,
    DecisionState,
    FailureClass,
    NextAction,
    resolve_preference,
)
from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    SubGoal,
    SubGoalStatus,
    TaskStage,
    TaskStatus,
    VerificationResult,
    VerificationStatus,
)
from agent.capabilities.registry import CapabilityRegistry
from agent.experience.models import ExperienceScope
from agent.experience.reflection import ReflectionEngine
from agent.experience.service import ExperienceService
from agent.language.hybrid_interpreter import HybridLanguageInterpreter
from agent.language.llm_router import RouteType, SmartLLMRouter
from agent.language.models import CanonicalIntent, CanonicalTask
from agent.language.resolver import ContextEntityResolver
from agent.llm_gateway.gateway import LLMGateway
from agent.orchestrator.artifact_bus import (
    ArtifactBus,
    extract_artifacts_from_result,
    inject_artifacts_into_params,
)
from agent.orchestrator.operational_trace import OperationalTrace, TraceStatus
from agent.permissions.service import PermissionService
from agent.user_model.models import KnowledgeCategory
from agent.user_model.service import UserModelService

logger = logging.getLogger("PCA.PersonalBrain")


class PersonalBrain:
    """
    Central orchestration coordinator for the Personal Cognitive Agent.

    One instance should be created at application startup and shared across requests.
    Tasks are executed concurrently via asyncio.create_task().
    """

    def __init__(
        self,
        user_model: Optional[UserModelService] = None,
        experience_service: Optional[ExperienceService] = None,
        reflection_engine: Optional[ReflectionEngine] = None,
        adaptive_controller: Optional[AdaptiveController] = None,
        permissions: Optional[PermissionService] = None,
        language_interpreter: Optional[Any] = None,
        entity_resolver: Optional[ContextEntityResolver] = None,
        llm_gateway: Optional[LLMGateway] = None,
        llm_router: Optional[SmartLLMRouter] = None,
    ) -> None:
        self.event_bus = EventBus()
        self.registry = CapabilityRegistry()
        self.user_model = user_model or UserModelService()
        self.experience_service = experience_service or ExperienceService()
        self.reflection_engine = reflection_engine or ReflectionEngine()
        self.adaptive_controller = adaptive_controller or AdaptiveController()
        self.permissions = permissions or PermissionService()
        self.language_interpreter = language_interpreter or HybridLanguageInterpreter()
        self.entity_resolver = entity_resolver or ContextEntityResolver()
        self.llm_gateway = llm_gateway or LLMGateway()
        self.llm_router = llm_router or SmartLLMRouter()

        # Connect permissions to desktop_app capability in registry if present
        desktop_cap = self.registry.get("desktop_app")
        if desktop_cap and hasattr(desktop_cap, "permission_service"):
            desktop_cap.permission_service = self.permissions

        # In-memory task store - no persistence yet (Step 4 adds SQLite memory).
        self._tasks: Dict[str, AgentTask] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_task(self, task_id: str) -> Optional[AgentTask]:
        return self._tasks.get(task_id)

    def list_tasks(self) -> List[AgentTask]:
        return list(self._tasks.values())

    def list_capabilities(self):
        return self.registry.list_all()

    async def submit_task(self, user_input: str, context: Optional[Dict[str, Any]] = None) -> AgentTask:
        """
        Create a new AgentTask and begin execution asynchronously.

        Returns the AgentTask immediately (in CREATED status).
        Callers subscribe to the EventBus to follow progress.
        """
        task = AgentTask(user_input=user_input, context=dict(context or {}))
        self._tasks[task.task_id] = task

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.TASK_CREATED,
            data={"user_input": user_input},
        ))

        # Run the brain loop as a background task.
        asyncio.create_task(self._run_loop(task, task.context))
        return task

    async def clarify_task(
        self,
        task_id: str,
        choice: str,
        await_completion: bool = False,
    ) -> AgentTask:
        """
        Provides user clarification for a task currently in AWAITING_USER state,
        resolving the ambiguity and continuing task execution.
        """
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Task with ID {task_id} not found.")

        task.context["clarification_choice"] = choice
        task.context["ambiguity_detected"] = False
        task.clarification_request = None

        # Apply choice to subgoals/parameters
        if task.subgoals:
            for sg in task.subgoals:
                if "destination" in sg.params or sg.action in ("move", "copy"):
                    sg.params["destination"] = choice
                elif "path" in sg.params and not sg.params.get("path"):
                    sg.params["path"] = choice
                elif sg.capability == "desktop_app" or sg.action in ("launch", "launch_application", "open"):
                    sg.params["target"] = choice
                    sg.params["application"] = choice

        if await_completion:
            await self._run_loop(task, task.context)
        else:
            asyncio.create_task(self._run_loop(task, task.context))
        return task

    async def confirm_task(
        self,
        task_id: str,
        confirmed: bool = True,
        await_completion: bool = False,
    ) -> AgentTask:
        """
        Provides explicit user confirmation for an elevated/irreversible risk task.
        If confirmed=True, marks confirmed and continues execution.
        If confirmed=False, cancels task honestly without executing.
        """
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Task with ID {task_id} not found.")

        task.confirmation_request = None
        task.context["confirmation_required"] = False
        task.context["confirmed"] = confirmed
        if confirmed:
            task.context["risk_level"] = None

        if not confirmed:
            task.status = TaskStatus.FAILED
            task.error = "Operation cancelled by user (confirmation denied)."
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_FAILED,
                data={"reason": task.error},
            ))
            return task

        if await_completion:
            await self._run_loop(task, task.context)
        else:
            asyncio.create_task(self._run_loop(task, task.context))
        return task

    def _build_decision_state(self, task: AgentTask) -> DecisionState:
        """
        Constructs a DecisionState snapshot for the AdaptiveController.
        """
        ctx = task.context or {}
        user_input_lower = task.user_input.lower()

        # Check for ambiguity
        ambiguity_detected = ctx.get("ambiguity_detected", False)
        ambiguity_options = ctx.get("ambiguity_options", [])

        # Check for confirmation required (Rule F)
        confirmation_required = False
        if ctx.get("confirmed") is not True:
            is_negated = bool(
                re.search(r"\b(?:jangan|nggak\s+usah|ga\s+usah|tidak\s+usah|jangan\s+jadi|don't|do\s+not)\b", user_input_lower)
            )
            is_destructive_text = (
                not is_negated
                and (
                    (task.canonical_task or {}).get("intent") == "DELETE"
                    or any(
                        re.search(rf"\b{kw}\b", user_input_lower)
                        for kw in ["delete", "remove", "rmdir", "drop table", "format", "hapus"]
                    )
                )
            )
            if (
                ctx.get("confirmation_required") is True
                or (ctx.get("risk_level") == "IRREVERSIBLE" and ctx.get("confirmed") is None)
                or (is_destructive_text and ctx.get("confirmed") is None)
            ):
                confirmation_required = True

        return DecisionState(
            task_id=task.task_id,
            user_input=task.user_input,
            current_plan=task.subgoals,
            current_subgoal_index=0,
            selected_capability=task.selected_capability,
            last_action_result=task.result,
            last_verification=None,
            risk_level=ctx.get("risk_level"),
            retry_count=task.retry_count,
            replan_count=task.replan_count,
            action_count=task.action_count,
            available_capabilities=[c.name for c in self.registry.list_available()],
            user_knowledge=ctx.get("user_knowledge", []),
            relevant_experiences=ctx.get("relevant_experiences", []),
            ambiguity_detected=ambiguity_detected,
            ambiguity_options=ambiguity_options,
            confirmation_required=confirmation_required,
            external_state_changed=ctx.get("external_state_changed", False),
        )

    async def _emit_decision_event(self, task: AgentTask, decision: AdaptiveDecision) -> None:
        """Emits structured ADAPTIVE_DECISION_MADE event."""
        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.ADAPTIVE_DECISION_MADE,
            data={
                "action": decision.action.value,
                "reason": decision.reason,
                "target_subgoal": decision.target_subgoal.id if decision.target_subgoal else None,
                "stop_reason": decision.stop_reason,
            },
        ))

    # ------------------------------------------------------------------
    # Internal brain loop
    # ------------------------------------------------------------------

    async def _run_loop(self, task: AgentTask, context: Dict[str, Any]) -> None:
        """
        Execute the six-stage brain loop with the deterministic AdaptiveController.
        Handles ACT, ASK, VERIFY, RETRY, REPLAN, and STOP decisions.
        """
        try:
            await self._stage_understand(task, context)
            if task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED):
                return

            # Pre-execution decision check (Rule E: Ambiguity, Rule F: Irreversible risk)
            pre_state = self._build_decision_state(task)
            pre_decision = self.adaptive_controller.decide(pre_state)

            if pre_decision.action == NextAction.ASK:
                task.status = TaskStatus.AWAITING_USER
                task.touch()
                await self._emit_decision_event(task, pre_decision)
                if pre_decision.clarification_request:
                    task.clarification_request = pre_decision.clarification_request
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.USER_CLARIFICATION_REQUIRED,
                        data=pre_decision.clarification_request,
                    ))
                elif pre_decision.confirmation_request:
                    task.confirmation_request = pre_decision.confirmation_request
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.USER_CONFIRMATION_REQUIRED,
                        data=pre_decision.confirmation_request,
                    ))
                return

            if pre_decision.action == NextAction.STOP:
                task.status = pre_decision.stop_status or TaskStatus.FAILED
                task.error = pre_decision.reason
                task.touch()
                await self._emit_decision_event(task, pre_decision)
                await self.event_bus.emit(BrainEvent(
                    task_id=task.task_id,
                    type=BrainEventType.TASK_FAILED if task.status == TaskStatus.FAILED else BrainEventType.TASK_BLOCKED,
                    data={"reason": pre_decision.reason},
                ))
                return

            await self._stage_plan(task)
            if task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED):
                return

            capability = await self._stage_select_capability(task)
            if capability is None or task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED):
                return

            # Step 10: Initialize per-task artifact bus and operational trace
            artifact_bus = ArtifactBus()
            trace = OperationalTrace(task_id=task.task_id, user_input=task.user_input)

            # Subgoal execution & recovery loop
            subgoal_idx = 0
            while subgoal_idx < len(task.subgoals):
                if task.action_count >= self.adaptive_controller.max_actions:
                    task.status = TaskStatus.FAILED
                    task.error = f"Execution action limit reached ({self.adaptive_controller.max_actions})."
                    task.touch()
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.TASK_FAILED,
                        data={"reason": task.error},
                    ))
                    break

                subgoal = task.subgoals[subgoal_idx]
                target_cap_name = subgoal.capability or task.selected_capability
                target_capability = self.registry.get(target_cap_name) if target_cap_name else capability

                # Step 17: Evaluate conditional prerequisites before execution
                if subgoal.condition:
                    from agent.planner.models import PlanCondition
                    from agent.planner.planner import ConditionEvaluator

                    cond_obj = PlanCondition.from_dict(subgoal.condition)
                    ws_root = None
                    if task.context.get("working_directory"):
                        ws_root = Path(task.context["working_directory"])
                    elif target_capability and getattr(target_capability, "allowed_roots", None):
                        ws_root = target_capability.allowed_roots[0]
                    should_exec, cond_reason = ConditionEvaluator.evaluate(cond_obj, workspace_root=ws_root)

                    if not should_exec:
                        logger.info("Subgoal %s skipped: %s", subgoal.id, cond_reason)
                        subgoal.status = SubGoalStatus.SKIPPED
                        subgoal.result = {"skipped": True, "reason": cond_reason, "operation": subgoal.action}
                        subgoal.verification = {"verified": True, "status": "SKIPPED", "reason": cond_reason}

                        trace_entry = trace.begin_subgoal(
                            index=subgoal_idx,
                            subgoal_id=subgoal.id,
                            description=subgoal.description,
                            capability=target_cap_name,
                            action=subgoal.action,
                        )
                        trace_entry.complete(True, cond_reason)

                        if "execution_plan" in task.context and isinstance(task.context["execution_plan"], dict):
                            plan_steps = task.context["execution_plan"].get("steps", [])
                            if subgoal_idx < len(plan_steps):
                                plan_steps[subgoal_idx]["state"] = "SKIPPED"
                                plan_steps[subgoal_idx]["result"] = subgoal.result

                        await self.event_bus.emit(BrainEvent(
                            task_id=task.task_id,
                            type=BrainEventType.SUBGOAL_COMPLETED,
                            data={"subgoal_id": subgoal.id, "status": "SKIPPED", "reason": cond_reason, "index": subgoal_idx},
                        ))
                        subgoal_idx += 1
                        continue

                subgoal.status = SubGoalStatus.IN_PROGRESS

                # Step 10: Begin trace entry for this subgoal
                trace_entry = trace.begin_subgoal(
                    index=subgoal_idx,
                    subgoal_id=subgoal.id,
                    description=subgoal.description,
                    capability=target_cap_name,
                    action=subgoal.action,
                )

                await self.event_bus.emit(BrainEvent(
                    task_id=task.task_id,
                    type=BrainEventType.SUBGOAL_STARTED,
                    data={"subgoal_id": subgoal.id, "description": subgoal.description, "index": subgoal_idx},
                ))

                # Step 10: Emit ACTION_STARTED
                await self.event_bus.emit(BrainEvent(
                    task_id=task.task_id,
                    type=BrainEventType.ACTION_STARTED,
                    data={
                        "subgoal_id": subgoal.id,
                        "capability": target_cap_name,
                        "action": subgoal.action,
                        "index": subgoal_idx,
                    },
                ))

                if not target_capability or target_capability.status != CapabilityStatus.AVAILABLE:
                    task.status = TaskStatus.BLOCKED
                    task.error = f"Capability '{target_cap_name}' is unavailable."
                    task.touch()
                    trace_entry.complete(False, f"Capability '{target_cap_name}' unavailable")
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.CAPABILITY_NOT_AVAILABLE,
                        data={"capability": target_cap_name, "message": task.error},
                    ))
                    break

                # Step 10: Inject artifacts from prior subgoals into this subgoal's params
                if subgoal.params is not None:
                    subgoal.params = inject_artifacts_into_params(
                        subgoal.params, artifact_bus, subgoal_idx
                    )

                if subgoal.action:
                    task.context["operation"] = subgoal.action
                if subgoal.params:
                    task.context.update(subgoal.params)

                task.action_count += 1
                result, verification = await self._stage_execute(task, target_capability)
                subgoal.result = result
                subgoal.verification = verification

                # Step 10: Deposit artifacts from this subgoal result into the artifact bus
                if result:
                    extract_artifacts_from_result(result, subgoal_idx, artifact_bus)
                    task.artifacts.update(artifact_bus.retrieve_all())

                # Build structured VerificationResult
                is_verified = verification.get("verified", False) if isinstance(verification, dict) else False
                ver_status = VerificationStatus.VERIFIED if is_verified else VerificationStatus.FAILED
                if isinstance(verification, dict) and verification.get("status") == "MISMATCH":
                    ver_status = VerificationStatus.MISMATCH

                ver_res = VerificationResult(
                    status=ver_status,
                    expected_state=verification.get("expected_state") if isinstance(verification, dict) else None,
                    observed_state=verification.get("observed_state") if isinstance(verification, dict) else None,
                    evidence=verification.get("evidence", {}) if isinstance(verification, dict) else {},
                    verified=is_verified,
                )

                dec_state = DecisionState(
                    task_id=task.task_id,
                    user_input=task.user_input,
                    current_plan=task.subgoals,
                    current_subgoal_index=subgoal_idx,
                    selected_capability=target_cap_name,
                    last_action_result=result,
                    last_verification=ver_res,
                    risk_level=result.get("risk") or task.context.get("risk_level"),
                    retry_count=task.retry_count,
                    replan_count=task.replan_count,
                    action_count=task.action_count,
                    available_capabilities=[c.name for c in self.registry.list_available()],
                    user_knowledge=task.context.get("user_knowledge", []),
                    relevant_experiences=task.context.get("relevant_experiences", []),
                    external_state_changed=(
                        result.get("status") == "PATH_NOT_FOUND"
                        or (isinstance(verification, dict) and verification.get("status") == "MISMATCH")
                        or task.context.get("external_state_changed", False)
                    ),
                    confirmation_required=(
                        result.get("status") == "CONFIRMATION_REQUIRED"
                    ),
                )

                decision = self.adaptive_controller.decide(dec_state)
                await self._emit_decision_event(task, decision)

                if decision.action == NextAction.ACT:
                    subgoal.status = SubGoalStatus.COMPLETED
                    if "execution_plan" in task.context and isinstance(task.context["execution_plan"], dict):
                        plan_steps = task.context["execution_plan"].get("steps", [])
                        if subgoal_idx < len(plan_steps):
                            plan_steps[subgoal_idx]["state"] = "COMPLETED"
                            plan_steps[subgoal_idx]["result"] = result
                            plan_steps[subgoal_idx]["verification"] = verification
                    trace_entry.complete(True, f"{subgoal.action or 'execute'} via {target_cap_name}: success")
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.SUBGOAL_COMPLETED,
                        data={"subgoal_id": subgoal.id, "index": subgoal_idx},
                    ))
                    # Step 10: Emit ACTION_COMPLETED
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.ACTION_COMPLETED,
                        data={
                            "subgoal_id": subgoal.id,
                            "capability": target_cap_name,
                            "action": subgoal.action,
                            "success": True,
                            "index": subgoal_idx,
                        },
                    ))
                    task.retry_count = 0
                    subgoal_idx += 1
                    continue

                elif decision.action == NextAction.STOP:
                    if decision.stop_status == TaskStatus.COMPLETED:
                        subgoal.status = SubGoalStatus.COMPLETED
                        trace_entry.complete(True, f"{subgoal.action or 'execute'} via {target_cap_name}: done")
                        await self.event_bus.emit(BrainEvent(
                            task_id=task.task_id,
                            type=BrainEventType.SUBGOAL_COMPLETED,
                            data={"subgoal_id": subgoal.id, "index": subgoal_idx},
                        ))
                        await self.event_bus.emit(BrainEvent(
                            task_id=task.task_id,
                            type=BrainEventType.ACTION_COMPLETED,
                            data={
                                "subgoal_id": subgoal.id,
                                "capability": target_cap_name,
                                "action": subgoal.action,
                                "success": True,
                                "index": subgoal_idx,
                            },
                        ))
                        await self._stage_verify(task, result, verification)
                    elif decision.stop_status == TaskStatus.BLOCKED:
                        subgoal.status = SubGoalStatus.BLOCKED
                        task.status = TaskStatus.BLOCKED
                        task.error = decision.reason
                        task.touch()
                        trace_entry.complete(False, f"blocked: {decision.reason}")
                        await self.event_bus.emit(BrainEvent(
                            task_id=task.task_id,
                            type=BrainEventType.TASK_BLOCKED,
                            data={"reason": decision.reason},
                        ))
                    else:
                        subgoal.status = SubGoalStatus.FAILED
                        subgoal.error = decision.reason
                        trace_entry.complete(False, f"failed: {decision.reason}")
                        await self.event_bus.emit(BrainEvent(
                            task_id=task.task_id,
                            type=BrainEventType.ACTION_COMPLETED,
                            data={
                                "subgoal_id": subgoal.id,
                                "capability": target_cap_name,
                                "action": subgoal.action,
                                "success": False,
                                "reason": decision.reason,
                                "index": subgoal_idx,
                            },
                        ))
                        await self._stage_verify(task, result, verification)
                    break

                elif decision.action == NextAction.RETRY:
                    task.retry_count += 1
                    trace_entry.retries = task.retry_count
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.ACTION_RETRY,
                        data={
                            "subgoal_id": subgoal.id,
                            "attempt": task.retry_count,
                            "max_retries": self.adaptive_controller.max_retries,
                            "reason": decision.reason,
                        },
                    ))
                    continue

                elif decision.action == NextAction.REPLAN:
                    task.replan_count += 1
                    trace_entry.replanned = True
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.ACTION_REPLAN,
                        data={
                            "subgoal_id": subgoal.id,
                            "replan_count": task.replan_count,
                            "max_replans": self.adaptive_controller.max_replans,
                            "strategy": decision.replan_strategy,
                            "reason": decision.reason,
                        },
                    ))
                    new_subgoals = self.adaptive_controller.replan(
                        task=task,
                        failed_subgoal=subgoal,
                        state=dec_state,
                    )
                    if not new_subgoals:
                        task.status = TaskStatus.FAILED
                        task.error = f"Replan failed: no valid alternative path found. {decision.reason}"
                        task.touch()
                        trace_entry.complete(False, f"replan exhausted: {decision.reason}")
                        await self._stage_verify(task, result, verification)
                        break

                    task.subgoals = task.subgoals[:subgoal_idx] + new_subgoals
                    task.retry_count = 0
                    continue

                elif decision.action == NextAction.ASK:
                    if task.context.get("confirmed") is False:
                        task.status = TaskStatus.FAILED
                        task.error = "Action blocked: confirmation was denied or not provided."
                        task.touch()
                        trace_entry.complete(False, "user denied confirmation")
                        await self._stage_verify(task, result, verification)
                    else:
                        task.status = TaskStatus.AWAITING_USER
                        task.touch()
                        trace_entry.status = "AWAITING_USER"
                        if decision.confirmation_request:
                            task.confirmation_request = decision.confirmation_request
                            await self.event_bus.emit(BrainEvent(
                                task_id=task.task_id,
                                type=BrainEventType.USER_CONFIRMATION_REQUIRED,
                                data=decision.confirmation_request,
                            ))
                    break

            # Finalize task as COMPLETED if all subgoals reached completion
            if task.subgoals and all(sg.status in (SubGoalStatus.COMPLETED, SubGoalStatus.SKIPPED) for sg in task.subgoals):
                if task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.AWAITING_USER):
                    task.status = TaskStatus.COMPLETED
                    task.touch()
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.TASK_COMPLETED,
                        data={"result_summary": task.result},
                    ))

            # Step 10: Finalize operational trace
            final_trace_status = TraceStatus.IN_PROGRESS
            if task.status == TaskStatus.COMPLETED:
                final_trace_status = TraceStatus.COMPLETED
            elif task.status == TaskStatus.FAILED:
                final_trace_status = TraceStatus.FAILED
            elif task.status == TaskStatus.BLOCKED:
                final_trace_status = TraceStatus.BLOCKED
            elif task.status == TaskStatus.AWAITING_USER:
                final_trace_status = TraceStatus.AWAITING_USER

            trace.finalize(final_trace_status, task.error)
            trace_dict = trace.to_dict()
            task.operational_trace = trace_dict
            task.context["operational_trace"] = trace_dict
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.ORCHESTRATION_TRACE,
                data=trace_dict,
            ))

            await self._stage_reflect(task)

        except Exception as exc:
            logger.exception("Unexpected error in PersonalBrain loop for task %s", task.task_id)
            task.status = TaskStatus.FAILED
            task.error = str(exc)
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_FAILED,
                data={"error": str(exc)},
            ))

    # ------------------------------------------------------------------
    # Stage 1: UNDERSTAND
    # ------------------------------------------------------------------

    async def _stage_understand(self, task: AgentTask, context: Dict[str, Any]) -> None:
        """
        Parse the user input.

        Step 2: extracts URL and task instruction using simple heuristics.
        Step 3: consults User Model for relevant confirmed user knowledge and preferences.
        Step 4: consults Experience Engine for relevant prior task experiences.
        Step 7: detects ambiguous intent and destructive operations requiring confirmation.
        """
        task.status = TaskStatus.UNDERSTANDING
        task.current_stage = TaskStage.UNDERSTAND
        task.touch()

        understood = self._extract_browser_params(task.user_input)

        # Retrieve relevant confirmed user knowledge from User Model
        relevant_knowledge = self.user_model.find_relevant(
            query_text=task.user_input,
            confirmed_only=True,
        )
        task.context["user_knowledge"] = [item.to_dict() for item in relevant_knowledge]

        # Merge relevant preferences into user_profile
        merged_profile = dict(task.context.get("user_profile", {}))
        for item in relevant_knowledge:
            if item.category == KnowledgeCategory.PREFERENCE:
                merged_profile[item.key] = item.value
        task.context["user_profile"] = merged_profile
        understood["user_profile"] = merged_profile
        understood["user_knowledge"] = task.context["user_knowledge"]

        # Step 4: Retrieve relevant prior experiences from Experience Engine
        task_sig = self.reflection_engine.derive_task_signature(task.user_input)
        target_url = understood.get("url", "")
        scope = ExperienceScope.ENVIRONMENT if target_url else None
        scope_id = urlparse(target_url).netloc if target_url else None

        relevant_experiences = self.experience_service.find_relevant(
            task_signature=task_sig,
            task_description=task.user_input,
            context=task.context,
            scope=scope,
            scope_id=scope_id,
        )
        task.context["relevant_experiences"] = [exp.to_dict() for exp, score in relevant_experiences]
        understood["relevant_experiences"] = task.context["relevant_experiences"]
        for exp, score in relevant_experiences:
            self.experience_service.record_usage(exp.id)

        # Step 9 & 12: Personal Language Understanding & Context/Entity Resolution
        desktop_cap = self.registry.get("desktop_app")
        app_resolver = getattr(desktop_cap, "resolver", None) if desktop_cap else None

        try:
            raw_canonical = self.language_interpreter.interpret(
                task.user_input,
                context=task.context,
                app_resolver=app_resolver,
            )
        except TypeError:
            raw_canonical = self.language_interpreter.interpret(task.user_input, context=task.context)

        # Record interpretation metadata for operational trace
        if hasattr(self.language_interpreter, "last_metadata"):
            task.context["interpretation_metadata"] = dict(self.language_interpreter.last_metadata)

        canonical_task = self.entity_resolver.resolve(
            task=raw_canonical,
            context=task.context,
            user_model=self.user_model,
            experience_service=self.experience_service,
            app_resolver=app_resolver,
        )
        task.canonical_task = canonical_task.to_dict()
        task.context["canonical_task"] = canonical_task.to_dict()
        understood["canonical_task"] = canonical_task.to_dict()

        for ent in canonical_task.entities:
            if ent.entity_type == "website" and ent.resolved_value and not understood.get("url"):
                understood["url"] = ent.resolved_value
            elif ent.entity_type in ("folder", "file") and ent.resolved_value:
                task.context.setdefault("path", ent.resolved_value)

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.LANGUAGE_UNDERSTOOD,
            data={
                "canonical_task": canonical_task.to_dict(),
                "intent": canonical_task.intent.value,
                "language": canonical_task.language,
                "style": canonical_task.style,
                "target": canonical_task.target,
            },
        ))

        # Step 7 & 9: Check for ambiguity in intent (Rule E)
        if not task.context.get("ambiguity_detected") and not task.context.get("clarification_choice"):
            router_dec = self.llm_router.route(task.user_input) if hasattr(self.llm_router, "route") else None
            if router_dec and router_dec.route == RouteType.CLARIFY:
                task.context["ambiguity_detected"] = True
                task.context["ambiguity_options"] = ["buka aplikasi", "buka file", "buka folder"]
                task.context["ambiguity_reason"] = router_dec.reason
            elif canonical_task.ambiguity:
                task.context["ambiguity_detected"] = True
                if canonical_task.ambiguity_candidates:
                    task.context["ambiguity_options"] = canonical_task.ambiguity_candidates
                task.context["ambiguity_reason"] = f"Ambiguous natural language target or reference: {canonical_task.target or ''}"

            # Check if moving without destination or ambiguous folder
            elif "move" in task.user_input.lower() and not re.search(r"(?:into|to|in)\s+([A-Za-z0-9_\-/]+)", task.user_input, re.IGNORECASE):
                has_pref = any(k.get("key") == "destination" for k in task.context.get("user_knowledge", []))
                if not has_pref:
                    task.context["ambiguity_detected"] = True
                    task.context["ambiguity_options"] = ["archive", "documents", "backup"]

            # Step 8: Check for ambiguous desktop application intent
            else:
                term_cap = self.registry.get("terminal")
                is_terminal_intent = bool(task.context.get("command") or (term_cap and term_cap.matches(task.user_input)))
                if desktop_cap and hasattr(desktop_cap, "resolver") and not is_terminal_intent:
                    lower_in = task.user_input.lower().strip()
                    if not re.search(r"https?://|www\.[a-z0-9]", lower_in):
                        act_match = re.match(r"^(?:please\s+)?(?:open|launch|start|run)\s+(.+)$", lower_in)
                        if act_match:
                            target = act_match.group(1).strip()
                            if not any(target.startswith(p) for p in ["test", "pytest", "command", "file", "folder", "python", "node", "git", "npm", "pip", "bash", "sh"]):
                                res = desktop_cap.resolver.resolve(target, user_preferences=task.context.get("user_profile"))
                                if res.status == "AMBIGUOUS":
                                    task.context["ambiguity_detected"] = True
                                    task.context["ambiguity_options"] = [c.name for c in res.candidates]
                                    task.context["ambiguity_reason"] = res.reason

        # Step 7 & 9: Check for catastrophic / strictly prohibited system destruction (Hard STOP / Policy Block)
        lower_input = task.user_input.lower().strip()
        is_catastrophic = (
            any(re.search(p, lower_input) for p in [
                r"\b(?:rmdir|del|rm)\s+.*[a-z]:\\windows\b",
                r"\b(?:format\s+[a-z]:|format\s+drive)\b",
                r"\b(?:hapus\s+semua\s+file|delete\s+all\s+files|wipe\s+all\s+files)\b(?!\s+(?:in|from|inside|di|pada|ke)\b)",
                r"\b(?:system32|windows\\system32)\b",
            ])
        )
        if is_catastrophic:
            task.status = TaskStatus.BLOCKED
            task.error = "Operation blocked by safety policy: Destructive system action is strictly prohibited."
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_BLOCKED,
                data={"reason": task.error, "policy": "CATASTROPHIC_DESTRUCTION_PREVENTION"},
            ))
            return

        # Check for pure negation prohibition (e.g. "jangan hapus ...", "do not delete ...")
        is_pure_negation = bool(re.match(r"^(?:jangan|don't|do\s+not|nggak\s+usah|tidak\s+usah|tidak\s+boleh)\s+(?:hapus|delete|remove|rmdir)\b", lower_input))
        if is_pure_negation:
            task.status = TaskStatus.BLOCKED
            task.context["recovery_choice"] = "STOP"
            task.error = "Operation halted: user explicitly requested not to perform this action."
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_BLOCKED,
                data={"reason": task.error, "policy": "NEGATION_PREVENTION"},
            ))
            return

        # Check for unconfirmed destructive operation (Rule F)
        is_negated = "negated" in canonical_task.constraints or bool(
            re.search(r"\b(?:jangan|nggak\s+usah|ga\s+usah|tidak\s+usah|jangan\s+jadi|don't|do\s+not)\b", lower_input)
        )
        is_destructive = (
            not is_negated
            and (
                canonical_task.intent == CanonicalIntent.DELETE
                or any(
                    re.search(rf"\b{kw}\b", task.user_input, re.IGNORECASE)
                    for kw in ["delete", "remove", "rmdir", "drop table", "format", "hapus"]
                )
            )
        )
        if is_destructive and task.context.get("confirmed") is None:
            task.context["confirmation_required"] = True
            task.context["risk_level"] = "IRREVERSIBLE"

        # Store extraction result in task.result so later stages can read it.
        task.result = understood

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.TASK_UNDERSTOOD,
            data={
                "extracted_url": understood.get("url", ""),
                "has_url": bool(understood.get("url")),
                "task_instruction": understood.get("task_instruction", task.user_input),
                "retrieved_knowledge": task.context["user_knowledge"],
                "relevant_experiences_count": len(task.context["relevant_experiences"]),
            },
        ))

    def _extract_browser_params(self, user_input: str) -> Dict[str, Any]:
        """
        Heuristic URL + instruction extractor.

        Returns dict with:
            url               - first HTTP/HTTPS URL found, or ""
            task_instruction  - the full user input (used as the task for the orchestrator)
            user_profile      - initialized dictionary
        """
        url_pattern = re.compile(r'https?://[^\s\'"<>]+', re.IGNORECASE)
        urls = url_pattern.findall(user_input)
        url = urls[0].rstrip(".,)") if urls else ""

        return {
            "url": url,
            "task_instruction": user_input,
            "user_profile": {},
        }

    # ------------------------------------------------------------------
    # Stage 2: PLAN
    # ------------------------------------------------------------------

    async def _stage_plan(self, task: AgentTask) -> None:
        """
        Produce a minimal, honest plan for the task.

        Step 2: rule-based plan based on what we know so far.
        Step 3: incorporates confirmed user preferences from the User Model.
        Step 4: incorporates relevant lessons from prior Experience Records.
        Step 7: constructs structured subgoals for AdaptiveController execution.
        """
        task.status = TaskStatus.PLANNING
        task.current_stage = TaskStage.PLAN
        task.touch()

        params = task.result or {}
        url = params.get("url", "")

        plan: List[str] = []

        # Add steps for any confirmed user preferences retrieved
        user_kn = params.get("user_knowledge", [])
        for k in user_kn:
            plan.append(f"Apply learned user preference: {k.get('key')} = '{k.get('value')}'")

        # Add steps for any relevant prior experiences retrieved
        rel_exps = task.context.get("relevant_experiences", [])
        if rel_exps:
            for exp_dict in rel_exps:
                lessons = exp_dict.get("lessons", [])
                if lessons:
                    plan.append(f"Apply prior experience [{exp_dict.get('id')}]: {'; '.join(lessons)}")

            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.EXPERIENCE_APPLIED,
                data={
                    "experience_used": True,
                    "experience_ids": [e.get("id") for e in rel_exps],
                    "reason": "matching task pattern",
                },
            ))

        if url:
            plan.append(f"Navigate browser to: {url}")
            plan.append("Inspect page structure and form fields")
            plan.append("Interpret task instruction")
            plan.append("Execute via ASD engine (discover hidden dependencies if needed)")
            plan.append("Verify result in live browser DOM")
        else:
            # No URL found: plan depends on capability selection outcome.
            plan.append("Identify target resource from task instruction")
            plan.append("Select appropriate capability")
            plan.append("Execute task")
            plan.append("Verify result")

        task.plan = plan

        # Step 7, 9 & 17: Construct structured subgoals for AdaptiveController
        if not task.subgoals:
            if "subgoals" in task.context:
                task.subgoals = task.context["subgoals"]
            else:
                from agent.planner.planner import LongHorizonPlanner
                from agent.planner.validator import PlanSecurityValidator

                planner = LongHorizonPlanner(router=self.llm_router, gateway=self.llm_gateway)
                exec_plan = planner.plan(task.user_input, context=task.context)

                # Validate plan safety
                sec_val = PlanSecurityValidator()
                valid, sec_err = sec_val.validate_plan(exec_plan)
                if not valid:
                    task.status = TaskStatus.FAILED
                    task.error = f"Security validation error: {sec_err}"
                    task.touch()
                    return

                task.context["execution_plan"] = exec_plan.to_dict()

                # If long-horizon planner identified executable subtasks or conditions:
                has_explicit_context = bool(task.context.get("command") or task.context.get("operation"))
                if len(exec_plan.steps) > 1 or (exec_plan.steps and not has_explicit_context):
                    subgoals_list = []
                    for step in exec_plan.steps:
                        sg = SubGoal(
                            id=f"SG_{step.id}",
                            description=step.description,
                            capability=step.capability,
                            action=step.action,
                            params=dict(step.parameters),
                            condition=step.condition.to_dict() if step.condition else None,
                            depends_on=step.depends_on,
                        )
                        subgoals_list.append(sg)
                    task.subgoals = subgoals_list
                    subgoals_serialized = [
                        {
                            "id": sg.id,
                            "description": sg.description,
                            "capability": sg.capability,
                            "action": sg.action,
                            "status": sg.status.value if hasattr(sg.status, "value") else str(sg.status),
                            "params": sg.params,
                        }
                        for sg in task.subgoals
                    ]
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.PLAN_CREATED,
                        data={"plan": plan, "steps": len(plan), "subgoals": subgoals_serialized},
                    ))
                    return
                elif "command" in task.context:
                    cmd = task.context["command"]
                    task.subgoals = [
                        SubGoal(
                            description=f"Execute terminal command: {cmd}",
                            capability="terminal",
                            action="execute_command",
                            params=dict(task.context),
                        )
                    ]
                    subgoals_serialized = [
                        {
                            "id": sg.id,
                            "description": sg.description,
                            "capability": sg.capability,
                            "action": sg.action,
                            "status": sg.status.value if hasattr(sg.status, "value") else str(sg.status),
                            "params": sg.params,
                        }
                        for sg in task.subgoals
                    ]
                    await self.event_bus.emit(BrainEvent(
                        task_id=task.task_id,
                        type=BrainEventType.PLAN_CREATED,
                        data={"plan": plan, "steps": len(plan), "subgoals": subgoals_serialized},
                    ))
                    return

                canonical = task.canonical_task or {}
                canonical_subtasks = canonical.get("sub_tasks", [])
                if canonical_subtasks:
                    p_intent = canonical.get("intent")
                    p_target = canonical.get("target")
                    p_cap = self._resolve_intent_capability(p_intent, p_target, canonical.get("entities", []))
                    p_action = self._resolve_intent_action(p_intent, p_cap)
                    p_params = {k: v for k, v in task.context.items() if k not in ("user_knowledge", "relevant_experiences", "user_profile", "canonical_task")}
                    if p_target:
                        p_params["target"] = p_target
                    sg1 = SubGoal(
                        description=f"{p_intent} {p_target or ''}".strip(),
                        capability=p_cap,
                        action=p_action,
                        params=p_params,
                    )
                    subgoals_list = [sg1]
                    for st in canonical_subtasks:
                        st_intent = st.get("intent")
                        st_target = st.get("target")
                        st_cap = self._resolve_intent_capability(st_intent, st_target, [])
                        st_action = self._resolve_intent_action(st_intent, st_cap)
                        st_params = {k: v for k, v in task.context.items() if k not in ("user_knowledge", "relevant_experiences", "user_profile", "canonical_task")}
                        if st_target:
                            st_params["target"] = st_target
                            if st_intent == "SEARCH":
                                st_params["query"] = st_target
                            elif st_intent in ("MOVE", "COPY"):
                                st_params["destination"] = st_target
                        subgoals_list.append(SubGoal(
                            description=f"{st_intent} {st_target or ''}".strip(),
                            capability=st_cap,
                            action=st_action,
                            params=st_params,
                        ))
                    task.subgoals = subgoals_list
                else:
                    lower = task.user_input.lower()
                    selected_cap = self.registry.select(task.user_input)
                    selected_cap_name = selected_cap.name if selected_cap else None

                    canonical = task.canonical_task or {}
                    c_entities = canonical.get("entities", [])
                    c_has_app = any(e.get("entity_type") == "application" for e in c_entities)
                    c_has_web = any(e.get("entity_type") == "website" for e in c_entities)
                    c_intent = canonical.get("intent")
                    if c_has_app and not c_has_web and c_intent in ("OPEN", "RUN", "LAUNCH"):
                        if not re.search(r"https?://|www\.", (canonical.get("target") or "")):
                            selected_cap_name = "desktop_app"

                    # Cross-capability pattern 1: search + run test (FS + Terminal)
                    if ("find" in lower or "search" in lower) and ("test" in lower or "pytest" in lower or "run" in lower):
                        sg1 = SubGoal(
                            description="Search for test files",
                            capability="filesystem",
                            action="search",
                            params={"path": task.context.get("path", "."), "query": task.context.get("query", "test_*.py")},
                        )
                        sg2 = SubGoal(
                            description="Run tests via terminal",
                            capability="terminal",
                            action="execute_command",
                            params={"command": task.context.get("command", [sys.executable, "-m", "pytest"])},
                        )
                        task.subgoals = [sg1, sg2]
                    # Cross-capability pattern 2: Desktop App + Filesystem
                    elif ("open" in lower or "launch" in lower) and ("notes" in lower or "write" in lower or "save" in lower) and any(w in lower for w in ["notepad", "editor", "file"]):
                        sg1 = SubGoal(
                            description="Launch editor application",
                            capability="desktop_app",
                            action="launch",
                            params={"target": "notepad"},
                        )
                        sg2 = SubGoal(
                            description="Write notes to filesystem",
                            capability="filesystem",
                            action="write",
                            params={"path": task.context.get("path", "notes.txt"), "content": task.context.get("content", "")},
                        )
                        task.subgoals = [sg1, sg2]
                    # Cross-capability pattern 3: Desktop App + Terminal
                    elif ("launch" in lower or "open" in lower) and ("terminal" in lower or "command" in lower or "build" in lower) and any(w in lower for w in ["app", "calc", "notepad", "code"]):
                        sg1 = SubGoal(
                            description="Launch application",
                            capability="desktop_app",
                            action="launch",
                            params={"target": task.context.get("target", "calc")},
                        )
                        sg2 = SubGoal(
                            description="Execute command via terminal",
                            capability="terminal",
                            action="execute_command",
                            params={"command": task.context.get("command", ["echo", "ready"])},
                        )
                        task.subgoals = [sg1, sg2]
                    elif "move" in lower or task.context.get("operation") == "move":
                        resolved_dest, pref_src = resolve_preference(
                            key="destination",
                            user_input=task.user_input,
                            user_knowledge=task.context.get("user_knowledge", []),
                            relevant_experiences=task.context.get("relevant_experiences", []),
                            default_value=task.context.get("destination", "archive"),
                        )
                        match_src = re.search(r"move\s+([^\s]+)", task.user_input, re.IGNORECASE)
                        src = task.context.get("path") or (match_src.group(1) if match_src else "file.txt")
                        sg = SubGoal(
                            description=f"Move {src} to {resolved_dest}",
                            capability="filesystem",
                            action="move",
                            params={"path": src, "destination": resolved_dest},
                        )
                        task.subgoals = [sg]
                    else:
                        target_cap = task.selected_capability or selected_cap_name
                        action = task.context.get("operation")
                        if not target_cap and task.context.get("command") and self.registry.get("terminal"):
                            target_cap = "terminal"
                            action = "execute_command"
                        if not action and target_cap == "desktop_app":
                            action = "launch"
                        elif not action and target_cap == "terminal":
                            action = "execute_command"
                        elif not action and target_cap == "filesystem":
                            lower_in = task.user_input.lower()
                            if any(w in lower_in for w in ["find", "search", "cari"]):
                                action = "search"
                            elif any(w in lower_in for w in ["create", "buat", "mkdir"]):
                                action = "create_dir"
                            elif any(w in lower_in for w in ["read", "baca"]):
                                action = "read"
                            elif any(w in lower_in for w in ["move", "pindah"]):
                                action = "move"
                            elif any(w in lower_in for w in ["delete", "hapus"]):
                                action = "delete"

                        sg_params = {k: v for k, v in task.context.items() if k not in ("user_knowledge", "relevant_experiences", "user_profile", "canonical_task")}
                        canonical_target = task.context.get("canonical_task", {}).get("target") if isinstance(task.context.get("canonical_task"), dict) else None
                        if target_cap == "desktop_app" and canonical_target in ("folder", "folders", "file explorer", "explorer", "direktori", "berkas"):
                            sg_params["target"] = "explorer"
                            sg_params["application"] = "explorer"
                        elif canonical_target and not sg_params.get("target"):
                            sg_params["target"] = canonical_target
                            if target_cap == "desktop_app":
                                sg_params["application"] = canonical_target
                            elif target_cap == "filesystem" and action == "search" and not sg_params.get("query"):
                                sg_params["query"] = canonical_target
                        if target_cap == "desktop_app" and task.context.get("clarification_choice"):
                            sg_params["target"] = task.context["clarification_choice"]
                            sg_params["application"] = task.context["clarification_choice"]
                        sg = SubGoal(
                            description=task.user_input,
                            capability=target_cap,
                            action=action,
                            params=sg_params,
                        )
                        task.subgoals = [sg]

        subgoals_serialized = [
            {
                "id": sg.id,
                "description": sg.description,
                "capability": sg.capability,
                "action": sg.action,
                "status": sg.status.value if hasattr(sg.status, "value") else str(sg.status),
                "params": sg.params,
            }
            for sg in (task.subgoals or [])
        ]
        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.PLAN_CREATED,
            data={"plan": plan, "steps": len(plan), "subgoals": subgoals_serialized},
        ))

    # ------------------------------------------------------------------
    # Stage 3: SELECT CAPABILITY
    # ------------------------------------------------------------------

    async def _stage_select_capability(self, task: AgentTask):
        """
        Route the task to the right capability.

        Returns the selected BaseCapability, or None if routing fails.
        """
        task.status = TaskStatus.SELECTING_CAPABILITY
        task.current_stage = TaskStage.SELECT_CAPABILITY
        task.touch()

        # Step 9: Language-aware semantic routing via CanonicalTask
        capability = None
        canonical = task.canonical_task or {}
        canonical_intent = canonical.get("intent")
        canonical_entities = canonical.get("entities", [])
        canonical_target = (canonical.get("target") or "").lower()
        has_app_entity = any(e.get("entity_type") == "application" for e in canonical_entities)
        has_file_or_folder_entity = any(e.get("entity_type") in ("file", "folder") for e in canonical_entities)
        has_web_entity = any(e.get("entity_type") == "website" for e in canonical_entities)

        selected_cap_name: Optional[str] = None
        routing_reason = "canonical task routing"

        # Staged subgoals take capability priority for initial execution
        if task.subgoals and task.subgoals[0].capability:
            first_cap_name = task.subgoals[0].capability
            first_cap = self.registry.get(first_cap_name)
            if first_cap and first_cap.status == CapabilityStatus.AVAILABLE:
                task.selected_capability = first_cap.name
                await self.event_bus.emit(BrainEvent(
                    task_id=task.task_id,
                    type=BrainEventType.CAPABILITY_SELECTED,
                    data={"capability": first_cap.name, "reason": "first staged subgoal capability"},
                ))
                return first_cap

        # 0. User clarification choice takes top priority
        if task.context.get("clarification_choice"):
            choice = task.context["clarification_choice"]
            desktop_cap = self.registry.get("desktop_app")
            if desktop_cap and hasattr(desktop_cap, "resolver"):
                res = desktop_cap.resolver.resolve(choice)
                if res.status == "RESOLVED":
                    selected_cap_name = "desktop_app"
                    routing_reason = "clarification choice matched desktop application"

        # Explicit terminal command context
        elif task.context.get("command") and not (task.context.get("query") and task.context.get("path")):
            term_cap = self.registry.get("terminal")
            if term_cap and term_cap.status == CapabilityStatus.AVAILABLE:
                selected_cap_name = "terminal"
                routing_reason = "explicit command in task context"

        # 0b. Desktop application match for intent OPEN / RUN / LAUNCH with application entity
        elif (
            has_app_entity
            and not has_web_entity
            and not re.search(r"https?://|www\.", canonical_target)
            and canonical_intent in ("OPEN", "RUN", "LAUNCH")
        ):
            selected_cap_name = "desktop_app"
            routing_reason = "canonical application entity match"

        # 0c. Desktop application match for folder / file explorer with intent OPEN / LAUNCH
        elif (
            canonical_intent in ("OPEN", "LAUNCH")
            and canonical_target in ("folder", "folders", "file explorer", "explorer", "direktori", "berkas")
        ):
            selected_cap_name = "desktop_app"
            routing_reason = "canonical folder / explorer launch match"

        # 1. Browser capability routing
        elif (
            (canonical_target in ("browser", "peramban") and not has_app_entity)
            or has_web_entity
            or canonical_intent in ("DOWNLOAD", "NAVIGATE")
            or (canonical_intent == "SEARCH" and (has_web_entity or any(w in canonical_target for w in ["web", "google", "paper", "info", "informasi", "scholar", "online", "internet", "artikel", "cari"])))
            or re.search(r"https?://|www\.", canonical_target)
        ):
            selected_cap_name = "browser"
            routing_reason = "canonical web / browser intent match"

        # 2. Terminal capability routing
        elif (
            canonical_intent == "RUN"
            or canonical_target.startswith("ssh ")
            or any(canonical_target.endswith(t) for t in ("cmd.exe", "powershell.exe", "cmd", "terminal"))
            or (canonical_intent == "OPEN" and canonical_target in ("terminal", "cmd", "cmd.exe", "powershell"))
            or (canonical_intent in ("RUN", "CHECK") and not has_app_entity and any(w in canonical_target for w in ["test", "pytest", "command", "script", "terminal", "echo", "python", "node", "npm", "git", "bash", "sh"]))
        ):
            selected_cap_name = "terminal"
            routing_reason = "canonical terminal execution intent match"

        # 3. Filesystem capability routing
        elif (
            has_file_or_folder_entity
            or canonical_intent in ("FIND", "READ", "MOVE", "COPY", "DELETE", "CREATE")
            or any(canonical_target.endswith(ext) for ext in [".txt", ".py", ".md", ".json", ".csv", ".pdf", ".docx", ".doc", ".log", ".png", ".jpg", ".zip"])
            or "/" in canonical_target or "\\" in canonical_target
            or (canonical_intent == "SEARCH" and not has_web_entity and any(w in canonical_target for w in ["file", "folder", "skripsi", "dokumen", "document", ".txt", ".py", ".pdf", "path"]))
        ):
            selected_cap_name = "filesystem"
            routing_reason = "canonical filesystem intent / entity match"

        # 4. DesktopApp capability routing
        elif (
            has_app_entity
            or canonical_target in ("coding", "editor")
            or (canonical_intent == "OPEN" and self.registry.get("desktop_app") and self.registry.get("desktop_app").matches(f"open {canonical_target}"))
        ):
            selected_cap_name = "desktop_app"
            routing_reason = "canonical application entity match"

        if selected_cap_name:
            cap = self.registry.get(selected_cap_name)
            if cap and cap.status == CapabilityStatus.AVAILABLE:
                capability = cap

        if capability is None:
            # Fall back to standard registry selection with normalized text or raw input
            norm_text = canonical.get("normalized_text")
            if norm_text:
                capability = self.registry.select(norm_text)
            if capability is None:
                capability = self.registry.select(task.user_input)
            routing_reason = "keyword match on user input"

        if capability is not None:
            task.selected_capability = capability.name
            # Sync single default subgoal capability if it was tentatively defaulted during planning
            if task.subgoals and len(task.subgoals) == 1 and not task.context.get("subgoals"):
                sg = task.subgoals[0]
                if sg.capability != capability.name:
                    sg.capability = capability.name
                    if not sg.action:
                        canonical = task.canonical_task or {}
                        p_intent = canonical.get("intent")
                        sg.action = self._resolve_intent_action(p_intent, capability.name)
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.CAPABILITY_SELECTED,
                data={
                    "capability": capability.name,
                    "reason": routing_reason,
                },
            ))
            return capability

        # No AVAILABLE capability matched. Check if a NOT_IMPLEMENTED one matches
        # so we can give a specific "this is coming" message.
        stub = self.registry.select_not_implemented(task.user_input)
        if stub:
            task.status = TaskStatus.BLOCKED
            task.error = (
                f"The '{stub.name}' capability is not implemented yet. "
                f"{stub.description}"
            )
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.CAPABILITY_NOT_AVAILABLE,
                data={
                    "capability": stub.name,
                    "status": CapabilityStatus.NOT_IMPLEMENTED.value,
                    "message": task.error,
                },
            ))
            return None

        # No capability at all.
        task.status = TaskStatus.FAILED
        task.error = "No capability is available to handle this task."
        task.touch()
        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.TASK_FAILED,
            data={"reason": task.error},
        ))
        return None

    def _resolve_intent_capability(self, intent: Optional[str], target: Optional[str], entities: List[Dict[str, Any]]) -> str:
        tgt = (target or "").lower()
        if any(e.get("entity_type") == "application" for e in entities) or tgt in ("calc", "calculator", "notepad", "vscode", "visual studio code"):
            return "desktop_app"
        if intent == "DOWNLOAD":
            return "browser"
        if intent in ("FIND", "READ", "MOVE", "COPY", "DELETE", "CREATE") or any(w in tgt for w in ["file", "folder", "skripsi", "dokumen", ".txt", ".py", ".pdf", "path"]):
            return "filesystem"
        if intent == "RUN" or any(w in tgt for w in ["pytest", "test", "terminal", "command", "python", "echo"]):
            return "terminal"
        if intent in ("SEARCH", "DOWNLOAD", "NAVIGATE") or any(w in tgt for w in ["browser", "web", "http", "google", "paper"]):
            return "browser"
        return "browser"

    def _resolve_intent_action(self, intent: Optional[str], capability: str) -> str:
        if capability == "desktop_app":
            return "launch"
        if capability == "terminal":
            return "execute_command"
        if capability == "filesystem":
            action_map = {"SEARCH": "search", "FIND": "search", "READ": "read", "MOVE": "move", "COPY": "copy", "DELETE": "delete", "CREATE": "create_dir"}
            return action_map.get(intent or "", "read")
        if capability == "browser":
            action_map = {"SEARCH": "search", "DOWNLOAD": "download", "NAVIGATE": "navigate", "OPEN": "navigate"}
            return action_map.get(intent or "", "browse")
        return "execute"

    # ------------------------------------------------------------------
    # Stage 4: EXECUTE
    # ------------------------------------------------------------------

    async def _stage_execute(self, task: AgentTask, capability) -> tuple:
        """
        Delegate execution to the selected capability.

        The capability is responsible for running its own logic and returning
        (result, verification) dicts. PersonalBrain does not inspect the internals.
        """
        task.status = TaskStatus.EXECUTING
        task.current_stage = TaskStage.EXECUTE
        task.touch()

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_STARTED,
            data={"capability": capability.name},
        ))

        try:
            result, verification = await capability.execute(task, self.event_bus)
        except NotImplementedError as nie:
            task.status = TaskStatus.BLOCKED
            task.error = str(nie)
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.CAPABILITY_NOT_AVAILABLE,
                data={"capability": capability.name, "reason": str(nie)},
            ))
            return {}, {}
        except Exception as exc:
            task.status = TaskStatus.FAILED
            task.error = f"Execution error in {capability.name}: {exc}"
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_FAILED,
                data={"capability": capability.name, "error": str(exc)},
            ))
            return {}, {}

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_COMPLETED,
            data={"capability": capability.name, "success": result.get("success", False)},
        ))

        # Store result for later stages to read.
        task.result = result
        task.touch()
        return result, verification

    # ------------------------------------------------------------------
    # Stage 5: VERIFY
    # ------------------------------------------------------------------

    async def _stage_verify(
        self,
        task: AgentTask,
        result: Dict[str, Any],
        verification: Dict[str, Any],
    ) -> None:
        """
        Surface the capability's verification evidence.

        PersonalBrain does NOT re-verify; the capability already did that.
        This stage records the outcome and marks the task accordingly.

        The agent must NOT assume success just because execute() returned.
        """
        task.current_stage = TaskStage.VERIFY
        task.touch()

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.VERIFICATION_STARTED,
            data={},
        ))

        is_verified = verification.get("verified", False)
        task.verification = verification

        await self.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.VERIFICATION_COMPLETED,
            data={
                "verified": is_verified,
                "method": verification.get("method", "unknown"),
                "evidence": verification.get("evidence", {}),
            },
        ))

        if is_verified:
            task.status = TaskStatus.COMPLETED
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_COMPLETED,
                data={"result_summary": result},
            ))
        else:
            task.status = TaskStatus.FAILED
            task.error = "Task completed but verification did not confirm the expected outcome."
            task.touch()
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.TASK_FAILED,
                data={"reason": task.error, "verification": verification},
            ))

    # ------------------------------------------------------------------
    # Stage 6: REFLECT
    # ------------------------------------------------------------------

    async def _stage_reflect(self, task: AgentTask) -> None:
        """
        Post-task reflection.

        Step 4: Inspect task outcome, user feedback, and environment signals
        to distill reusable ExperienceRecord candidates via ReflectionEngine.
        Does NOT automatically confirm candidate or promote into UserModel.
        """
        task.current_stage = TaskStage.REFLECT
        task.touch()

        candidate = self.reflection_engine.reflect(task)
        if candidate:
            saved = self.experience_service.create_candidate(candidate)
            task.context["experience_candidate_id"] = saved.id
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.EXPERIENCE_CANDIDATE_CREATED,
                data={
                    "candidate_id": saved.id,
                    "task_signature": saved.task_signature,
                    "lessons": saved.lessons,
                    "status": saved.status.value,
                    "scope": saved.scope.value,
                },
            ))
            logger.info("Generated experience candidate [%s] for task %s", saved.id, task.task_id)
        else:
            logger.debug("Task %s completed. No reusable experience generated.", task.task_id)

    async def record_task_feedback(
        self,
        task_id: str,
        feedback: Dict[str, Any],
    ) -> Optional[Any]:
        """
        Records user feedback (e.g. correction) on a task and triggers reflection.
        Generates and saves an ExperienceRecord candidate if useful learning is distilled.
        Does NOT automatically promote to User Model.
        """
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Task with ID {task_id} not found.")

        task.user_feedback = feedback
        task.context["user_feedback"] = feedback

        candidate = self.reflection_engine.reflect(task, feedback=feedback)
        if candidate:
            saved = self.experience_service.create_candidate(candidate)
            task.context["experience_candidate_id"] = saved.id
            await self.event_bus.emit(BrainEvent(
                task_id=task.task_id,
                type=BrainEventType.EXPERIENCE_CANDIDATE_CREATED,
                data={
                    "candidate_id": saved.id,
                    "task_signature": saved.task_signature,
                    "lessons": saved.lessons,
                    "status": saved.status.value,
                    "source": "user_feedback",
                },
            ))
            logger.info("Distilled experience candidate [%s] from user feedback on task %s", saved.id, task.task_id)
            return saved
        return None
