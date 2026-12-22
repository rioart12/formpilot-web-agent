"""
Model Context Protocol (MCP) Server for FormPilot / Alexa+.
Exposes verified Autonomous State-Discovery (ASD) tools for programmatic and conversational execution.
Fully session-aware and compliant with MCP Specification 2025-11-25.
"""

import asyncio
import hashlib
import json
import logging
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from playwright.async_api import async_playwright, Page, BrowserContext

from asd_agent.state.models import Action, FormObservation
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine
from asd_agent.effects.effect_inferer import RuleBasedEffectInferer
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.probing.models import HypothesisGenerationRequest
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator
from asd_agent.probing.probe_selector import ProbeSelector
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.planning.dynamic_replanner import DynamicReplanner, PlanningMode
from asd_agent.planning.goal_tracker import GoalTracker
from backend.bedrock_provider import BedrockHypothesisProvider

logger = logging.getLogger("FormPilot.MCP")


@dataclass
class MCPSessionContext:
    """Isolated execution state per active MCP session."""
    session_id: str
    url: str
    task_instruction: str
    user_profile: Dict[str, Any]
    task_fingerprint: str
    form_fingerprint: str
    browser_context: Optional[BrowserContext] = None
    page: Optional[Page] = None
    playwright: Optional[Any] = None
    graph: Optional[BehavioralGraph] = None
    goal_tracker: Optional[GoalTracker] = None
    replanner: Optional[DynamicReplanner] = None
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)


class FormPilotMCPServer:
    """
    Session-aware Model Context Protocol (MCP) Server for FormPilot.
    Exposes 12 canonical product tools wrapping the real ASD research and execution engine.
    Compliant with MCP specification 2025-11-25.
    """

    PROTOCOL_VERSION = "2025-11-25"
    SERVER_NAME = "FormPilot-MCP-Server"
    SERVER_VERSION = "1.0.0"

    TOOL_DEFINITIONS = [
        {
            "name": "inspect_url",
            "description": "Validates URL safety, checks supported protocols, and classifies automation feasibility.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Target web page URL to inspect"},
                    "session_id": {"type": "string", "description": "Optional session identifier"}
                },
                "required": ["url"]
            }
        },
        {
            "name": "inspect_form",
            "description": "Inspects visible form controls on the page and identifies unsatisfied user goals.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["session_id"]
            }
        },
        {
            "name": "interpret_task",
            "description": "Parses natural-language user instructions into structured goals and entity values.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_instruction": {"type": "string", "description": "Natural language instruction from the user"},
                    "session_id": {"type": "string", "description": "Optional session identifier"}
                },
                "required": ["task_instruction"]
            }
        },
        {
            "name": "map_task_to_fields",
            "description": "Maps structured task intent to candidate form fields deterministically with type validation.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_intent": {"type": "object", "description": "Structured intent object or field values dictionary"},
                    "form_schema": {"type": "object", "description": "Optional inspected form schema"},
                    "session_id": {"type": "string", "description": "Optional session identifier"}
                },
                "required": ["task_intent"]
            }
        },
        {
            "name": "generate_probe",
            "description": "Generates semantic prior hypotheses and selects the optimal safe exploratory probe.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["session_id"]
            }
        },
        {
            "name": "execute_safe_probe",
            "description": "Dispatches an exploratory probe with verified DOM restoration and delta measurement.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target field control identifier"},
                    "value": {"description": "Probe value to test"},
                    "op": {"type": "string", "description": "Interaction operation (e.g. select, fill)", "default": "select"},
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["target", "value", "session_id"]
            }
        },
        {
            "name": "observe_state_delta",
            "description": "Measures physical DOM mutation resulting from an action without restoring it.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target field control identifier"},
                    "value": {"description": "Value to apply"},
                    "op": {"type": "string", "description": "Interaction operation", "default": "select"},
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["target", "value", "session_id"]
            }
        },
        {
            "name": "confirm_effect",
            "description": "Registers a verified causal dependency edge in the Empirical Behavioral Graph.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "Source field name"},
                    "condition_value": {"type": "string", "description": "Value that triggers the effect"},
                    "effect": {"type": "string", "description": "Taxonomy effect type (e.g. REVEALS, ENABLES)"},
                    "target": {"type": "string", "description": "Target field revealed or modified"},
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["source", "condition_value", "effect", "target", "session_id"]
            }
        },
        {
            "name": "fill_field",
            "description": "Fills a single visible form field with native dispatch and live DOM verification.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target field control identifier"},
                    "value": {"description": "Value to populate"},
                    "op": {"type": "string", "description": "Interaction operation", "default": "fill"},
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["target", "value", "session_id"]
            }
        },
        {
            "name": "validate_form",
            "description": "Verifies that all required profile fields are visible, filled, and satisfied.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["session_id"]
            }
        },
        {
            "name": "request_submission_confirmation",
            "description": "Prepares pre-submission validation summary and confirmation metadata for user review.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["session_id"]
            }
        },
        {
            "name": "submit_form",
            "description": "Dispatches the final form submission and verifies affirmative confirmation banner.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "submit_target": {"type": "string", "description": "Submit button selector or role", "default": "submit_btn"},
                    "session_id": {"type": "string", "description": "Active session identifier"}
                },
                "required": ["session_id"]
            }
        }
    ]

    def __init__(self):
        self.sessions: Dict[str, MCPSessionContext] = {}
        self.default_session_id: Optional[str] = None
        self.executor = ActionExecutor()
        self.stabilizer = StateStabilizer()
        self.inferer = RuleBasedEffectInferer()
        self.bedrock = BedrockHypothesisProvider()
        self.hypo_gen = SemanticHypothesisGenerator(llm_provider=self.bedrock)
        self.probe_selector = ProbeSelector()

    # --- Backward compatibility accessors ---
    @property
    def page(self) -> Optional[Page]:
        ctx = self._get_context(self.default_session_id)
        return ctx.page if ctx else None

    @page.setter
    def page(self, val: Optional[Page]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.page = val

    @property
    def browser_context(self) -> Optional[BrowserContext]:
        ctx = self._get_context(self.default_session_id)
        return ctx.browser_context if ctx else None

    @browser_context.setter
    def browser_context(self, val: Optional[BrowserContext]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.browser_context = val

    @property
    def playwright(self):
        ctx = self._get_context(self.default_session_id)
        return ctx.playwright if ctx else None

    @playwright.setter
    def playwright(self, val):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.playwright = val

    @property
    def graph(self) -> Optional[BehavioralGraph]:
        ctx = self._get_context(self.default_session_id)
        return ctx.graph if ctx else None

    @graph.setter
    def graph(self, val: Optional[BehavioralGraph]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.graph = val

    @property
    def goal_tracker(self) -> Optional[GoalTracker]:
        ctx = self._get_context(self.default_session_id)
        return ctx.goal_tracker if ctx else None

    @goal_tracker.setter
    def goal_tracker(self, val: Optional[GoalTracker]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.goal_tracker = val

    @property
    def replanner(self) -> Optional[DynamicReplanner]:
        ctx = self._get_context(self.default_session_id)
        return ctx.replanner if ctx else None

    @replanner.setter
    def replanner(self, val: Optional[DynamicReplanner]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.replanner = val

    @property
    def user_profile(self) -> Dict[str, Any]:
        ctx = self._get_context(self.default_session_id)
        return ctx.user_profile if ctx else {}

    @user_profile.setter
    def user_profile(self, val: Dict[str, Any]):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.user_profile = val

    @property
    def task_instruction(self) -> str:
        ctx = self._get_context(self.default_session_id)
        return ctx.task_instruction if ctx else ""

    @task_instruction.setter
    def task_instruction(self, val: str):
        ctx = self._get_context(self.default_session_id)
        if ctx:
            ctx.task_instruction = val

    def _get_context(self, session_id: Optional[str] = None) -> Optional[MCPSessionContext]:
        """Resolves target session context by explicit ID, default, or single active session."""
        sid = session_id or self.default_session_id
        if sid and sid in self.sessions:
            ctx = self.sessions[sid]
            ctx.last_accessed = time.time()
            return ctx
        if not sid and len(self.sessions) == 1:
            ctx = next(iter(self.sessions.values()))
            ctx.last_accessed = time.time()
            return ctx
        return None

    def _require_context(self, session_id: Optional[str] = None) -> MCPSessionContext:
        """Resolves target session context or raises ValueError."""
        ctx = self._get_context(session_id)
        if not ctx:
            target = session_id or "default"
            raise ValueError(f"Session '{target}' not found or has expired.")
        if not ctx.page:
            raise RuntimeError(f"Session '{ctx.session_id}' has no active browser page.")
        return ctx

    # --- Session Lifecycle ---
    async def initialize_session(
        self,
        url: str,
        user_profile: Optional[Dict[str, Any]] = None,
        task_instruction: str = "",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Initializes a new isolated Playwright browser context and ASD session."""
        sid = session_id or f"MCP_{uuid.uuid4().hex[:8]}"
        user_prof = user_profile or {}

        task_fp = hashlib.sha256(task_instruction.strip().lower().encode()).hexdigest()[:12]
        form_fp = hashlib.sha256(url.strip().lower().encode()).hexdigest()[:12]

        graph = BehavioralGraph(form_id=sid)
        goal_tracker = GoalTracker(user_profile=user_prof)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)

        p = await async_playwright().start()
        browser = await p.chromium.launch(headless=True)
        b_context = await browser.new_context()
        page = await b_context.new_page()

        # Handle local file resolution if internal forms path
        target = url
        if target.startswith("/forms/"):
            fname = target.split("/forms/")[-1]
            local_file = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired" / fname
            target = f"file:///{local_file.as_posix()}"

        await page.goto(target)
        await page.wait_for_load_state("domcontentloaded")

        ctx = MCPSessionContext(
            session_id=sid,
            url=target,
            task_instruction=task_instruction,
            user_profile=user_prof,
            task_fingerprint=task_fp,
            form_fingerprint=form_fp,
            browser_context=b_context,
            page=page,
            playwright=p,
            graph=graph,
            goal_tracker=goal_tracker,
            replanner=replanner,
        )

        self.sessions[sid] = ctx
        self.default_session_id = sid

        logger.info(f"Initialized MCP session {sid} for target {target}")
        return {
            "status": "initialized",
            "session_id": sid,
            "url": target,
            "task_fingerprint": task_fp,
            "form_fingerprint": form_fp,
        }

    async def close_session(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Tears down the browser context and cleans up session resources."""
        sid = session_id or self.default_session_id
        if not sid or sid not in self.sessions:
            return {"status": "not_found", "session_id": sid}

        ctx = self.sessions.pop(sid)
        try:
            if ctx.browser_context:
                await ctx.browser_context.close()
            if ctx.playwright:
                await ctx.playwright.stop()
        except Exception as e:
            logger.warning(f"Error tearing down session {sid}: {e}")

        if self.default_session_id == sid:
            self.default_session_id = next(iter(self.sessions)) if self.sessions else None

        logger.info(f"Closed MCP session {sid}")
        return {"status": "closed", "session_id": sid}

    # --- Tool 1: inspect_url ---
    async def inspect_url(self, url: str, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Validates URL safety, checks supported protocols, and classifies automation feasibility."""
        from backend.url_safety import URLSafetyValidator
        validator = URLSafetyValidator(allow_local_dev=True)
        is_safe, norm_url, reason = validator.validate_url(url)
        return {
            "status": "ok",
            "is_safe": is_safe,
            "normalized_url": norm_url,
            "rejection_reason": reason,
            "support_level": "SUPPORTED" if is_safe else "UNSUPPORTED",
        }

    # --- Tool 2: inspect_form ---
    async def inspect_form(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Inspects visible form controls on the page and identifies unfulfilled goals."""
        ctx = self._require_context(session_id)
        from backend.form_inspector import FormInspector
        schema = await FormInspector.inspect_page(ctx.page)
        obs = await StateExtractor.extract_observation(ctx.page)
        ctx.goal_tracker.update_goals(obs)
        blocked = ctx.goal_tracker.get_blocked_goals()
        visible_ids = [f.id for f in schema.fields if f.visible]
        return {
            "status": "ok",
            "page_title": schema.page_title,
            "total_fields": len(schema.fields),
            "total_visible_fields": len(visible_ids),
            "visible_field_ids": visible_ids,
            "missing_goals": blocked,
            "all_goals_satisfied": ctx.goal_tracker.is_all_satisfied(),
        }

    # --- Tool 3: interpret_task ---
    async def interpret_task(self, task_instruction: str, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Interprets freeform task description into structured task intent using Bedrock."""
        from backend.task_interpreter import TaskInterpreter
        interpreter = TaskInterpreter(bedrock_provider=self.bedrock)
        intent = await interpreter.interpret_task(task_instruction)
        return {
            "status": "ok",
            "objective": intent.objective,
            "field_values": intent.field_values,
            "constraints": intent.constraints,
            "unknowns": intent.unknowns,
        }

    # --- Tool 4: map_task_to_fields ---
    async def map_task_to_fields(
        self,
        task_intent: Dict[str, Any],
        form_schema: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Maps structured intent values to candidate form controls deterministically."""
        from backend.field_mapper import FieldMapper
        from backend.task_interpreter import TaskIntent
        from backend.form_inspector import PageFormSchema, FormInspector

        ctx = self._get_context(session_id)
        if not form_schema and ctx and ctx.page:
            schema = await FormInspector.inspect_page(ctx.page)
        elif form_schema:
            schema = PageFormSchema(**form_schema)
        else:
            schema = PageFormSchema(page_url="", page_title="", forms=[], fields=[], actions=[])

        mapper = FieldMapper()
        intent_obj = TaskIntent(**task_intent) if not isinstance(task_intent, TaskIntent) else task_intent
        res = mapper.map_intent_to_form(intent_obj, schema)
        return {
            "status": "ok",
            "mapped_fields": res.mapped_fields,
            "missing_required_fields": res.missing_required_fields,
            "hidden_required_fields": res.hidden_required_fields,
            "ambiguous_fields": res.ambiguous_fields,
            "invalid_fields": res.invalid_fields,
            "is_valid": res.is_valid,
            "summary": res.status_summary,
        }

    # --- Tool 5: generate_probe ---
    async def generate_probe(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Generates semantic prior hypotheses and selects the optimal safe probe."""
        ctx = self._require_context(session_id)
        obs = await StateExtractor.extract_observation(ctx.page)
        ctx.goal_tracker.update_goals(obs)
        blocked = ctx.goal_tracker.get_blocked_goals()

        req = HypothesisGenerationRequest(
            observation=obs,
            user_profile=ctx.user_profile,
            target_missing_fields=blocked,
        )
        hypotheses = await self.hypo_gen.generate_hypotheses(req)
        probe_res = self.probe_selector.select_probe(
            observation=obs,
            user_profile=ctx.user_profile,
            target_missing_fields=blocked,
            hypotheses=hypotheses,
        )
        if not probe_res:
            return {
                "status": "ok",
                "selected_probe": None,
                "reason": "No safe probe available or budget exhausted",
            }

        act = probe_res.selected_action
        return {
            "status": "ok",
            "selected_probe": {
                "op": act.op,
                "target": act.target,
                "value": act.value,
                "rationale": act.rationale,
            },
            "candidate_hypotheses": [
                {
                    "source": h.source,
                    "target": h.target,
                    "effect": h.effect.value if hasattr(h.effect, "value") else str(h.effect),
                    "confidence": getattr(h, "confidence", 0.8),
                }
                for h in (hypotheses.hypothesized_edges[:3] if hypotheses else [])
            ],
        }

    # --- Tool 6: execute_safe_probe ---
    async def execute_safe_probe(
        self,
        target: str,
        value: Any,
        op: str = "select",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispatches an atomic exploratory probe with verified baseline restoration."""
        ctx = self._require_context(session_id)
        obs_initial = await StateExtractor.extract_observation(ctx.page)
        prior_val = obs_initial.fields.get(target, None)
        prior_str = prior_val.value if prior_val else ""

        action = Action(op=op, target=target, value=value, is_safe=True, action_type="exploration")
        obs_restored, delta, is_verified, obs_probe = await self.executor.execute_and_restore(
            page=ctx.page,
            action=action,
            prior_value=prior_str,
            initial_obs=obs_initial,
        )

        effects = self.inferer.infer_effects(action, delta)
        added_edges = []
        for eff in effects:
            try:
                edge = ctx.graph.add_empirical_evidence(
                    action=action,
                    delta=delta,
                    effect=eff.effect,
                    target=eff.target,
                    before_obs=obs_initial,
                    after_obs=obs_probe,
                )
                added_edges.append(edge)
            except Exception as e:
                logger.warning(f"Error adding evidence to graph: {e}")

        return {
            "status": "ok",
            "restoration_verified": is_verified,
            "probe": {"field": target, "value": str(value)},
            "state_change": {"added_fields": delta.revealed_fields},
            "inferred_effects": [
                {"source": e.source, "effect": e.effect.value if hasattr(e.effect, "value") else str(e.effect), "target": e.target}
                for e in effects
            ],
            "confirmed_rules": [
                {"source": edge.source, "effect": edge.effect.value if hasattr(edge.effect, "value") else str(edge.effect), "target": edge.target}
                for edge in added_edges
            ],
        }

    # --- Tool 7: observe_state_delta ---
    async def observe_state_delta(
        self,
        target: str,
        value: Any,
        op: str = "select",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Observes the physical DOM delta resulting from an action without restoring it."""
        ctx = self._require_context(session_id)
        obs_before = await StateExtractor.extract_observation(ctx.page)
        action = Action(op=op, target=target, value=value, is_safe=True)
        await self.executor.execute_action(ctx.page, action)
        obs_after = await StateExtractor.extract_observation(ctx.page)

        delta = StateDeltaEngine.compute_delta(obs_before, obs_after)
        return {
            "status": "ok",
            "added_fields": delta.revealed_fields,
            "revealed_fields": delta.revealed_fields,
            "removed_fields": delta.hidden_fields,
            "modified_fields": [m[0] for m in delta.options_mutated] + [v[0] for v in delta.validation_mutated],
        }

    # --- Tool 8: confirm_effect ---
    def confirm_effect(
        self,
        source: str,
        condition_value: str,
        effect: str,
        target: str,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Manually adds a verified causal edge to the Empirical Behavioral Graph."""
        ctx = self._require_context(session_id)
        from asd_agent.graph.models import EmpiricalEdge, EdgeStatus
        from asd_agent.state.models import TaxonomyEffect

        eff_enum = TaxonomyEffect(effect)
        edge_id = EmpiricalEdge.compute_edge_id(
            source=source,
            condition_op="EQUALS",
            condition_val=condition_value,
            action_op="select",
            effect=eff_enum,
            target=target,
        )
        edge = EmpiricalEdge(
            edge_id=edge_id,
            source=source,
            condition_operator="EQUALS",
            condition_value=condition_value,
            action_op="select",
            effect=eff_enum,
            target=target,
            status=EdgeStatus.CONFIRMED,
        )
        ctx.graph.edges[edge_id] = edge
        ctx.graph.vertices.add(source)
        ctx.graph.vertices.add(target)
        return {
            "status": "confirmed",
            "effect": {
                "trigger": f"{source}={condition_value}",
                "type": effect,
                "target": target,
            },
            "rule": f"{source}={condition_value} -> {effect} -> {target}",
        }

    # --- Tool 9: fill_field ---
    async def fill_field(
        self,
        target: str,
        value: Any,
        op: str = "fill",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fills a single visible form field with the specified value and verifies DOM update."""
        ctx = self._require_context(session_id)
        # Auto-detect select elements if op is fill
        tag = await ctx.page.evaluate(
            """(targetId) => {
                const el = document.getElementById(targetId) ||
                           document.querySelector(`[name="${targetId}"]`);
                return el ? el.tagName.toLowerCase() : 'input';
            }""",
            target,
        )
        effective_op = "select" if (tag == "select" and op == "fill") else op
        action = Action(op=effective_op, target=target, value=value, is_safe=True, action_type="execution")
        await self.executor.execute_action(ctx.page, action)

        # Post-fill DOM verification
        actual_val = await ctx.page.evaluate(
            """(targetId) => {
                const el = document.getElementById(targetId) ||
                           document.querySelector(`[name="${targetId}"]`);
                if (!el) return null;
                return el.value !== undefined ? String(el.value) : el.textContent;
            }""",
            target,
        )
        verified = (actual_val == str(value)) if actual_val is not None else False

        return {
            "status": "ok",
            "target": target,
            "value": str(value),
            "dom_verified": verified,
        }

    # --- Tool 10: validate_form ---
    async def validate_form(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Checks whether all required profile fields are visible, filled, and satisfied."""
        ctx = self._require_context(session_id)
        obs = await StateExtractor.extract_observation(ctx.page)
        ctx.goal_tracker.update_goals(obs)
        blocked = ctx.goal_tracker.get_blocked_goals()
        from asd_agent.planning.goal_tracker import GoalStatus
        unfilled = [fid for fid, goal in ctx.goal_tracker.goals.items() if goal.status != GoalStatus.SATISFIED]
        return {
            "status": "ok",
            "is_valid": len(blocked) == 0 and len(unfilled) == 0,
            "blocked_goals": blocked,
            "unfilled_goals": unfilled,
        }

    # --- Tool 11: request_submission_confirmation ---
    async def request_submission_confirmation(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Prepares pre-submission validation summary and confirmation metadata."""
        from asd_agent.planning.goal_tracker import GoalStatus
        ctx = self._require_context(session_id)
        obs = await StateExtractor.extract_observation(ctx.page)
        ctx.goal_tracker.update_goals(obs)
        blocked = ctx.goal_tracker.get_blocked_goals()
        unfilled = [fid for fid, goal in ctx.goal_tracker.goals.items() if goal.status != GoalStatus.SATISFIED]
        is_ready = (len(blocked) == 0 and len(unfilled) == 0)
        return {
            "status": "ok",
            "is_ready_to_submit": is_ready,
            "satisfied_fields_count": len(ctx.user_profile) - len(unfilled),
            "unfilled_goals": unfilled,
            "blocked_goals": blocked,
            "status_summary": "READY TO SUBMIT: All required goals satisfied." if is_ready else "NEEDS ATTENTION: Incomplete fields.",
            "requires_human_confirmation": True,
        }

    # --- Tool 12: submit_form ---
    async def submit_form(self, submit_target: str = "submit_btn", session_id: Optional[str] = None) -> Dict[str, Any]:
        """Dispatches the form submission action and verifies affirmative confirmation banner."""
        ctx = self._require_context(session_id)
        action = Action(op="click", target=submit_target, value="submit", is_safe=False, action_type="execution")
        await self.executor.execute_action(ctx.page, action)

        obs_final = await StateExtractor.extract_observation(ctx.page)
        from asd_agent.agents.base_agent import BaseAgent
        is_complete = BaseAgent.is_task_complete(None, obs_final)

        # Check affirmative confirmation banner in live DOM
        dom_verified = await ctx.page.evaluate(
            """() => {
                const selectors = [
                    '#submission-confirmation',
                    '#submission_status',
                    '#transfer-confirmation',
                    '.confirmation-banner',
                    '.success-message',
                    '.success-msg',
                    '.alert-success'
                ];
                for (const sel of selectors) {
                    const el = document.querySelector(sel);
                    if (el) {
                        const style = window.getComputedStyle(el);
                        if (style.display !== 'none' && style.visibility !== 'hidden') {
                            return true;
                        }
                    }
                }
                return false;
            }"""
        )

        return {
            "status": "ok",
            "submission_dispatched": True,
            "is_task_complete": is_complete,
            "task_complete": is_complete,
            "dom_verified": dom_verified,
            "confirmed_in_dom": dom_verified,
            "final_url": ctx.page.url,
        }

    # --- Research & Backward Compatibility Tools ---
    async def get_form_state(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Returns structural state of all active form fields."""
        ctx = self._require_context(session_id)
        obs = await StateExtractor.extract_observation(ctx.page)
        return {
            "status": "ok",
            "fields": {
                k: {
                    "tag": f.tag,
                    "role": f.role,
                    "visible": f.visible,
                    "enabled": f.enabled,
                    "required": f.required,
                    "value": f.value,
                    "options": f.options,
                }
                for k, f in obs.fields.items()
            }
        }

    def get_behavioral_graph(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Returns all confirmed causal dependency edges in the Behavioral Graph."""
        ctx = self._get_context(session_id)
        if not ctx or not ctx.graph:
            return {"status": "ok", "confirmed_edges": []}
        return {
            "status": "ok",
            "confirmed_edges": [
                {
                    "source": e.source,
                    "effect": e.effect.value if hasattr(e.effect, "value") else str(e.effect),
                    "target": e.target,
                    "condition_value": e.condition_value,
                }
                for e in ctx.graph.get_confirmed_edges()
            ]
        }
