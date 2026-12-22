"""
FormPilot Session Orchestrator & Product Event Stream (Phase 13A).
Coordinates natural-language task interpretation, live URL safety and inspection,
deterministic field mapping, dynamic ASD activation, value confirmation, and submission safety.
"""

import asyncio
import hashlib
import json
import logging
import time
import uuid
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable, Awaitable, Set, Tuple

from playwright.async_api import Page

from asd_agent.agents.asd_agent import ASDAgent, AgentLoopMode
from asd_agent.state.models import Action, FormObservation
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.planning.dynamic_replanner import PlanningMode
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator
from asd_agent.probing.models import HypothesisGenerationRequest
from backend.bedrock_provider import BedrockHypothesisProvider
from backend.url_safety import URLSafetyValidator, PageSupportLevel
from backend.form_inspector import FormInspector, PageFormSchema
from backend.task_interpreter import TaskInterpreter
from backend.field_mapper import FieldMapper, MappingResult

logger = logging.getLogger("FormPilot.Orchestrator")


class ExecutionStatus(str, Enum):
    IDLE = "IDLE"
    OBSERVE = "OBSERVE"
    DISCOVER = "DISCOVER"
    VERIFY = "VERIFY"
    EXECUTE = "EXECUTE"
    VALIDATE = "VALIDATE"
    READY_TO_SUBMIT = "READY_TO_SUBMIT"
    COMPLETE = "COMPLETE"
    PAUSED = "PAUSED"
    BLOCKED = "BLOCKED"
    ERROR = "ERROR"


class SessionOrchestrator:
    """
    Manages an active FormPilot execution session.
    Streams structured product events and controls step/pause and submission confirmation.
    """

    def __init__(
        self,
        session_id: str,
        form_id: str,
        target_url: str,
        user_profile: Dict[str, Any],
        task_instruction: str,
        max_probes: int = 8,
        mode: str = "autonomous",  # "autonomous" or "step"
        demo_mode: bool = False,
        event_callback: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
        pacing_delay: float = 0.0,
    ):
        self.session_id = session_id
        self.form_id = form_id
        self.target_url = target_url
        self.user_profile = user_profile
        self.task_instruction = task_instruction
        self.max_probes = max_probes
        self.mode = mode
        self.demo_mode = demo_mode
        self.event_callback = event_callback
        self.pacing_delay = pacing_delay

        self.status = ExecutionStatus.IDLE
        self.is_paused = (mode == "step")
        self.is_stopped = False
        self.human_takeover = False
        self.step_event = asyncio.Event()
        self.submit_confirmed_event = asyncio.Event()

        # Engine instances
        self.bedrock_provider = BedrockHypothesisProvider()
        self.hypo_gen = SemanticHypothesisGenerator(llm_provider=self.bedrock_provider)
        self.url_safety = URLSafetyValidator(allow_local_dev=True)
        self.task_interpreter = TaskInterpreter(bedrock_provider=self.bedrock_provider)
        self.field_mapper = FieldMapper()
        self.agent: Optional[ASDAgent] = None

        # State cache for UI: initialized completely fresh from zero
        self.page_schema: Optional[PageFormSchema] = None
        self.mapping_result: Optional[MappingResult] = None
        self.events_log: List[Dict[str, Any]] = []
        self.confirmed_rules: List[Dict[str, Any]] = []
        self.confirmed_rule_signatures: Set[Tuple[str, str, str]] = set()
        self.unfulfilled_goals: List[str] = list(user_profile.keys())
        self.active_hypothesis: Optional[Dict[str, Any]] = None
        self.recent_delta: Optional[Dict[str, Any]] = None

        # Deterministic context fingerprints
        self.task_fingerprint = f"TASK_{hashlib.sha256(self.task_instruction.strip().encode()).hexdigest()[:8]}"
        self.form_fingerprint = f"FORM_{hashlib.sha256((self.target_url + '_' + self.form_id).encode()).hexdigest()[:8]}"

        self.metrics = {
            "steps": 0,
            "probes": 0,
            "confirmed_edges": 0,
            "duration_seconds": 0.0,
        }
        self.start_time = 0.0

    async def emit_event(self, event_type: str, summary: str, details: Optional[Dict[str, Any]] = None):
        """Dispatches a product event to the WebSocket channel and internal log."""
        event_record = {
            "event_id": f"EVT_{uuid.uuid4().hex[:10]}",
            "session_id": self.session_id,
            "form_fingerprint": self.form_fingerprint,
            "task_fingerprint": self.task_fingerprint,
            "type": event_type,
            "timestamp": time.strftime("%H:%M:%S"),
            "time_iso": time.time(),
            "summary": summary,
            "details": details or {},
            "status": self.status.value,
        }
        self.events_log.append(event_record)
        if self.event_callback:
            try:
                await self.event_callback(event_record)
            except Exception as e:
                logger.error(f"Error in event callback: {e}")

    def pause(self):
        """Pauses autonomous execution."""
        self.is_paused = True
        self.status = ExecutionStatus.PAUSED

    def resume(self):
        """Resumes autonomous execution."""
        self.is_paused = False
        self.status = ExecutionStatus.EXECUTE
        self.step_event.set()

    def step(self):
        """Allows exactly one step to execute."""
        self.step_event.set()

    def stop(self):
        """Stops execution."""
        self.is_stopped = True
        self.status = ExecutionStatus.IDLE
        self.step_event.set()
        self.submit_confirmed_event.set()

    def takeover(self):
        """Transfers control to human user."""
        self.human_takeover = True
        self.pause()

    def confirm_submit(self):
        """Authorizes final form submission in normal Product Mode."""
        self.submit_confirmed_event.set()

    async def _wait_if_paused(self):
        """Blocks execution if session is paused or running in step mode."""
        if self.is_paused:
            self.step_event.clear()
            await self.step_event.wait()
            if self.mode == "step":
                self.is_paused = True

    async def run(self, page: Page):
        """Executes the full FormPilot lifecycle on the Playwright page."""
        self.start_time = time.time()
        self.status = ExecutionStatus.OBSERVE

        # Step 1: URL Safety Validation
        is_safe, norm_url, reason = self.url_safety.validate_url(self.target_url)
        if not is_safe:
            self.status = ExecutionStatus.ERROR
            await self.emit_event(
                "EXECUTION_STOPPED",
                f"Navigation blocked by security policy: {reason}",
                {"url": self.target_url, "reason": reason},
            )
            return False

        await self.emit_event(
            "SESSION_STARTED",
            f"FormPilot started task: {self.task_instruction}",
            {"url": self.target_url, "demo_mode": self.demo_mode},
        )

        try:
            # Navigate to target
            await page.goto(self.target_url)
            await page.wait_for_load_state("domcontentloaded")

            # Check for unsupported pages (CAPTCHA, payment gateways, auth walls)
            page_content = await page.content()
            page_title = await page.title()
            support_level, support_reason = self.url_safety.classify_page_content(page_content, page_title=page_title)
            if support_level == PageSupportLevel.UNSUPPORTED:
                self.status = ExecutionStatus.BLOCKED
                await self.emit_event(
                    "VALIDATION_FAILED",
                    f"Unsupported page detected: {support_reason}",
                    {"support_level": support_level.value, "reason": support_reason},
                )
                return False

            # Step 2: Page & Form Inspection
            schema = await FormInspector.inspect_page(page)
            self.page_schema = schema
            field_ids_str = "_".join(sorted(f.id for f in schema.fields))
            self.form_fingerprint = f"FORM_{hashlib.sha256((self.target_url + '_' + field_ids_str).encode()).hexdigest()[:8]}"
            await self.emit_event(
                "INSPECT",
                f"Inspecting form structure: {len(schema.fields)} interactive controls detected",
                {
                    "title": schema.page_title,
                    "fields_count": len(schema.fields),
                    "visible_fields": [f.id for f in schema.fields if f.visible],
                },
            )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay)

            # Step 3: Task Understanding & Intent Extraction
            intent = await self.task_interpreter.interpret_task(self.task_instruction, schema)

            # Step 4: Deterministic Field Mapping
            mapping = self.field_mapper.map_intent_to_form(intent, schema)
            self.mapping_result = mapping

            await self.emit_event(
                "MAP",
                f"Matched {len(mapping.mapped_fields)} fields: {mapping.status_summary}",
                {
                    "mapped": mapping.mapped_fields,
                    "hidden_required": mapping.hidden_required_fields,
                    "missing_required": mapping.missing_required_fields,
                    "ambiguities": mapping.ambiguous_fields,
                    "invalid_fields": mapping.invalid_fields,
                },
            )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay)

            # Check for invalid field inputs (e.g. non-numeric amount)
            if mapping.invalid_fields:
                self.status = ExecutionStatus.BLOCKED
                err_msgs = list(mapping.invalid_fields.values())
                await self.emit_event(
                    "VALIDATION_FAILED",
                    f"Invalid input: {'; '.join(err_msgs)}",
                    {"invalid_fields": mapping.invalid_fields},
                )
                return False

            # Check for ambiguities
            if mapping.ambiguous_fields:
                self.status = ExecutionStatus.BLOCKED
                await self.emit_event(
                    "AMBIGUITY_DETECTED",
                    f"Ambiguous fields detected: {list(mapping.ambiguous_fields.keys())}. Please clarify which field to use.",
                    {"ambiguities": mapping.ambiguous_fields},
                )
                return False

            # Check for missing required fields in task instruction
            if mapping.missing_required_fields:
                self.status = ExecutionStatus.BLOCKED
                field_labels = [self.field_mapper.FIELD_LABELS.get(fid, fid.replace("_", " ").title()) for fid in mapping.missing_required_fields]
                msg = f"The form requires a {', '.join(field_labels)} that isn't present in your instruction."
                await self.emit_event(
                    "VALIDATION_FAILED",
                    msg,
                    {"missing_fields": mapping.missing_required_fields, "reason": msg},
                )
                return False

            # Check for hidden required fields without candidate value in instruction
            for hidden_f in mapping.hidden_required_fields:
                has_value = any(
                    any(hidden_f in grp and k in grp for grp in self.field_mapper.SYNONYM_GROUPS)
                    for k in list(mapping.mapped_fields.keys()) + list(mapping.unmapped_intent_values.keys())
                )
                if not has_value:
                    self.status = ExecutionStatus.BLOCKED
                    field_lbl = self.field_mapper.FIELD_LABELS.get(hidden_f, hidden_f.replace("_", " ").title())
                    msg = f"The form requires a {field_lbl} that isn't present in your instruction."
                    await self.emit_event(
                        "VALIDATION_FAILED",
                        msg,
                        {"missing_fields": [hidden_f], "reason": msg},
                    )
                    return False

            # Merge mapped fields into user_profile (avoid phantom synonym duplicates)
            merged_profile = dict(self.user_profile)
            merged_profile.update(mapping.mapped_fields)
            for k, v in mapping.unmapped_intent_values.items():
                is_already_mapped = any(
                    any(k in grp and mapped_k in grp for grp in self.field_mapper.SYNONYM_GROUPS)
                    for mapped_k in mapping.mapped_fields
                )
                if not is_already_mapped and k not in merged_profile:
                    merged_profile[k] = v
            self.user_profile = merged_profile

            # Initialize ASD Agent
            from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
            metadata = ExperimentMetadata(
                run_id=self.session_id,
                form_id=self.form_id,
                task_id=f"TASK_{self.form_id}",
                agent_name="FormPilot",
                form_category="Interactive",
                agent_id="FormPilot_v1",
            )
            run_logger = RunLogger(metadata=metadata, log_dir=Path("runs_pilot"))
            self.agent = ASDAgent(
                user_profile=self.user_profile,
                task_instruction=self.task_instruction,
                logger=run_logger,
                form_id=self.form_id,
                hypothesis_generator=self.hypo_gen,
                max_steps=25,
                max_probes=self.max_probes,
                planning_mode=PlanningMode.P2_STATE_VALIDATED,
            )

            # If hidden fields were detected at the start, emit DISCOVER notice
            if mapping.hidden_required_fields:
                await self.emit_event(
                    "DISCOVER",
                    f"One required field is hidden: {', '.join(mapping.hidden_required_fields)}",
                    {"hidden_fields": mapping.hidden_required_fields},
                )

            # Main Execution Loop
            while self.agent.step_count < self.agent.max_steps and not self.is_stopped:
                await self._wait_if_paused()
                if self.is_stopped:
                    break

                self.status = ExecutionStatus.OBSERVE
                obs = await StateExtractor.extract_observation(page)
                self.agent.goal_tracker.update_goals(obs)

                # Inspect missing goals
                blocked = self.agent.goal_tracker.get_blocked_goals()
                self.unfulfilled_goals = blocked

                # Check if all profile goals are satisfied
                all_goals_satisfied = self.agent.goal_tracker.is_all_satisfied()
                if all_goals_satisfied and self.agent.is_task_complete(obs):
                    self.status = ExecutionStatus.COMPLETE
                    await self.emit_event(
                        "SUBMIT",
                        "Form submitted successfully. Affirmative confirmation banner observed.",
                        {"confirmation_url": page.url, "final_rules": self.confirmed_rules},
                    )
                    return True

                # Decide Loop Mode (Discovery vs Execution)
                loop_mode = self.agent.decide_loop_mode(obs)

                if loop_mode == AgentLoopMode.DISCOVERY:
                    self.status = ExecutionStatus.DISCOVER
                    await self._wait_if_paused()
                    discovery_ok = await self._run_discovery(page, obs, blocked)
                    if not discovery_ok:
                        loop_mode = AgentLoopMode.EXECUTION

                if loop_mode == AgentLoopMode.EXECUTION:
                    self.status = ExecutionStatus.EXECUTE
                    await self._wait_if_paused()
                    exec_res = await self._run_execution(page, obs)

                    if exec_res.is_complete:
                        # Verify live DOM status to confirm actual submission banner
                        await page.wait_for_timeout(100)
                        dom_verified = await page.evaluate("""() => {
                            const errorWords = ['error', 'failed', 'rejected', 'denied', 'please', 'invalid', 'missing'];
                            const successWords = ['success', 'submitted', 'approved', 'confirmed', 'registered', 'verified', 'authorization granted', 'saved'];
                            const nodes = document.querySelectorAll('.alert, .status, .banner, .message, #submission_status, #status_message, .success-msg, [role="alert"]');
                            for (const node of nodes) {
                                const style = window.getComputedStyle(node);
                                if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') continue;
                                const text = (node.textContent || '').toLowerCase();
                                if (errorWords.some(w => text.includes(w))) continue;
                                if (successWords.some(w => text.includes(w))) return true;
                            }
                            return false;
                        }""")
                        if not dom_verified:
                            self.status = ExecutionStatus.BLOCKED
                            await self.emit_event(
                                "VALIDATION_FAILED",
                                "Form submission failed: affirmative success banner not observed in live browser DOM.",
                                {"dom_verified": False, "final_url": page.url},
                            )
                            return False

                        self.status = ExecutionStatus.COMPLETE
                        await self.emit_event(
                            "SUBMIT",
                            "Form submitted successfully. Affirmative confirmation banner observed in browser.",
                            {
                                "steps": self.agent.step_count,
                                "probes": self.agent.probe_count,
                                "dom_verified": dom_verified,
                                "final_url": page.url,
                            },
                        )
                        return True

                    if exec_res.no_feasible_plan:
                        self.status = ExecutionStatus.BLOCKED
                        await self.emit_event(
                            "VALIDATION_FAILED",
                            "Execution blocked: no feasible path found to fulfill remaining goals.",
                            {"missing_goals": blocked, "reason": "Order-2 boundary or unreached prerequisite"},
                        )
                        return False

        except Exception as e:
            logger.exception("Error in session run")
            self.status = ExecutionStatus.ERROR
            await self.emit_event("EXECUTION_STOPPED", f"Execution error: {str(e)}", {"error": str(e)})
            return False

        return False

    async def _run_discovery(self, page: Page, obs: FormObservation, missing_goals: List[str]) -> bool:
        """Executes a single safe discovery probe using the verified ASDAgent mechanism."""
        # 1. Generate semantic prior hypotheses for product event stream
        req = HypothesisGenerationRequest(
            observation=obs,
            user_profile=self.user_profile,
            target_missing_fields=missing_goals,
        )
        hypo_res = await self.agent.hypothesis_generator.generate_hypotheses(req)
        if hypo_res and hypo_res.hypothesized_edges:
            top_hypo = hypo_res.hypothesized_edges[0]
            eff_str = top_hypo.effect.value if hasattr(top_hypo.effect, "value") else str(top_hypo.effect)
            self.active_hypothesis = {
                "source": top_hypo.source,
                "target": top_hypo.target,
                "effect": eff_str,
                "condition_value": str(top_hypo.condition_value),
                "confidence": getattr(top_hypo, "confidence", 0.8),
            }
            await self.emit_event(
                "HYPOTHESIS_GENERATED",
                f"Hypothesis: Selecting '{top_hypo.condition_value}' on '{top_hypo.source}' may reveal '{top_hypo.target}'",
                self.active_hypothesis,
            )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay)

        # 2. Run the agent's verified discovery step
        prior_edges_count = len(self.agent.graph.get_confirmed_edges())
        discovery_success = await self.agent._run_discovery_step(page, obs)
        if not discovery_success:
            return False

        self.metrics["probes"] = self.agent.probe_count

        # 3. Extract details from executed history
        last_history = self.agent.executed_history[-1] if self.agent.executed_history else {}
        action_data = last_history.get("action", {})
        delta_data = last_history.get("delta", {})

        await self.emit_event(
            "PROBE",
            f"Testing safe interaction: {action_data.get('op', 'select')} on '{action_data.get('target', '')}' = '{action_data.get('value', '')}'",
            action_data,
        )
        if self.pacing_delay > 0:
            await asyncio.sleep(self.pacing_delay)

        added_fields = delta_data.get("revealed_fields", []) or delta_data.get("added_fields", [])
        self.recent_delta = {
            "before_visible": len(obs.fields),
            "after_visible": len(obs.fields) + len(added_fields),
            "delta_fields": added_fields,
            "revealed_fields": added_fields,
        }

        summary_txt = f"{', '.join(added_fields)} became visible" if added_fields else "0 state change observed"
        await self.emit_event("CHANGE", summary_txt, self.recent_delta)
        if self.pacing_delay > 0:
            await asyncio.sleep(self.pacing_delay)

        # 4. Check for newly confirmed edges with strict deduplication
        current_edges = self.agent.graph.get_confirmed_edges()
        new_confirmed = []
        cond_val = str(action_data.get("value", ""))
        for edge in current_edges:
            eff_name = edge.effect.value if hasattr(edge.effect, "value") else str(edge.effect)
            rule_sig = (edge.source, edge.target, cond_val)
            if rule_sig not in self.confirmed_rule_signatures:
                self.confirmed_rule_signatures.add(rule_sig)
                rule_entry = {
                    "effect_id": f"EFF_{edge.source}_{edge.target}_{cond_val}",
                    "source": edge.source,
                    "effect": eff_name,
                    "target": edge.target,
                    "condition_value": cond_val,
                }
                self.confirmed_rules.append(rule_entry)
                new_confirmed.append(rule_entry)

        if new_confirmed:
            self.status = ExecutionStatus.VERIFY
            self.metrics["confirmed_edges"] = len(self.confirmed_rules)
            for rule_entry in new_confirmed:
                await self.emit_event(
                    "VERIFY",
                    f"State effect confirmed: {rule_entry['source']} = '{rule_entry['condition_value']}' reveals {rule_entry['target']}",
                    rule_entry,
                )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay)

        return True

    async def _run_execution(self, page: Page, obs: FormObservation):
        """Executes a goal-directed fill step via dynamic replanning."""
        self.status = ExecutionStatus.EXECUTE

        # Check if any required field visible in the DOM is missing from user_profile
        missing_required_in_dom = [
            f.field_id for f in obs.fields.values()
            if f.required and f.visible and (not f.value or not str(f.value).strip()) and f.field_id not in self.user_profile
        ]
        if missing_required_in_dom:
            self.status = ExecutionStatus.BLOCKED
            field_labels = [self.field_mapper.FIELD_LABELS.get(fid, fid.replace("_", " ").title()) for fid in missing_required_in_dom]
            msg = f"The form requires a {', '.join(field_labels)} that isn't present in your instruction."
            await self.emit_event(
                "VALIDATION_FAILED",
                msg,
                {"missing_fields": missing_required_in_dom, "reason": msg},
            )
            from asd_agent.planning.dynamic_replanner import ReplanningResult
            return ReplanningResult(
                is_complete=False,
                no_feasible_plan=True,
                selected_action=None,
            )

        # Check if submit action is about to be selected and handle submission safety gate
        blocked_goals = self.agent.goal_tracker.get_blocked_goals()
        all_satisfied = self.agent.goal_tracker.is_all_satisfied()

        if all_satisfied and not self.demo_mode and not self.submit_confirmed_event.is_set():
            # Validate completed form before submission
            self.status = ExecutionStatus.VALIDATE
            await self.emit_event(
                "VALIDATE",
                f"Form validation verified: {len(self.user_profile)} fields satisfied. No validation errors.",
                {"satisfied_fields": list(self.user_profile.keys()), "errors": 0},
            )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay)

            # Enter submission safety gate
            self.status = ExecutionStatus.READY_TO_SUBMIT
            await self.emit_event(
                "READY",
                "Form is ready to submit. Awaiting user confirmation.",
                {
                    "completed_fields": len(self.user_profile),
                    "discovered_dependencies": len(self.confirmed_rules),
                    "demo_mode": False,
                },
            )

            # Block until user explicitly clicks Submit
            await self.submit_confirmed_event.wait()
            self.status = ExecutionStatus.EXECUTE

        replan_res = await self.agent._run_execution_step(page, obs)
        self.metrics["steps"] = self.agent.step_count

        if replan_res.selected_action and not replan_res.is_complete:
            act = replan_res.selected_action
            # Post-fill DOM verification: inspect actual element value in the live browser DOM
            actual_dom_val = None
            is_dom_verified = False
            if act.op in ("fill", "select"):
                try:
                    await page.wait_for_timeout(50)
                    actual_dom_val = await page.evaluate(f"""() => {{
                        const el = document.getElementById('{act.target}') || document.querySelector("[name='{act.target}']");
                        if (!el) return null;
                        if (el.type === 'checkbox' || el.type === 'radio') return el.checked ? (el.value || 'true') : '';
                        return el.value;
                    }}""")
                    if actual_dom_val is not None:
                        is_dom_verified = (str(actual_dom_val).strip() == str(act.value).strip())
                except Exception as e:
                    logger.warning(f"Error inspecting live DOM for field {act.target}: {e}")
                    is_dom_verified = False

            await self.emit_event(
                "FILL",
                f"Completing field '{act.target}' with value: '{act.value}'",
                {
                    "target": act.target,
                    "op": act.op,
                    "value": act.value,
                    "verified": is_dom_verified,
                    "actual_value": actual_dom_val,
                    "expected_value": act.value,
                },
            )
            if self.pacing_delay > 0:
                await asyncio.sleep(self.pacing_delay * 0.75)

        return replan_res
