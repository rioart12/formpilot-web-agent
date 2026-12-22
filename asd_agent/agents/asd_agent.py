"""
Stage 10: Closed-Loop Active State-Effect Discovery Agent (ASD-Agent)
Connects all developmental stages:
- Stage 5: Semantic Hypothesis Generator (prior guidance only, evidence_level=0)
- Stage 8: Risk-Aware Active Probe Selector (heuristic exploration)
- Stage 2–3: Browser instrumentation, execution, and stabilization
- Stage 4: Deterministic semantic state delta & rule-based effect inference
- Stage 9: Empirical learned behavioral graph (evidence_level >= 1)
- Stage 10: Dynamic goal-aware replanning with P0/P1/P2 planning modes
Decides dynamically between DISCOVERY and EXECUTION modes at every state transition.
"""

from enum import Enum
from typing import Dict, List, Any, Optional, Tuple, Set
from playwright.async_api import Page

from asd_agent.agents.base_agent import BaseAgent
from asd_agent.state.models import Action, FormObservation, TaxonomyEffect
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine
from asd_agent.effects.effect_inferer import RuleBasedEffectInferer
from asd_agent.graph.models import EdgeStatus
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.probing.models import HypothesisGenerationRequest, HypothesisGenerationResult
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator
from asd_agent.probing.llm_provider import BaseLLMProvider, MockLLMProvider
from asd_agent.probing.probe_selector import ProbeSelector
from asd_agent.probing.probe_scorer import AblationMode
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus
from asd_agent.planning.constraint_translator import ConstraintTranslator, ConstraintType
from asd_agent.planning.dynamic_replanner import DynamicReplanner, PlanningMode, ReplanningResult
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.execution.safety_guard import SafetyGuard
from asd_agent.telemetry.run_logger import RunLogger


class AgentLoopMode(str, Enum):
    DISCOVERY = "DISCOVERY"    # Exploring uncertain form behavior using safe active probes
    EXECUTION = "EXECUTION"    # Executing goal-directed actions via dynamic replanning


class ASDAgent(BaseAgent):
    """Full closed-loop Active State-Effect Discovery Agent."""

    def __init__(
        self,
        user_profile: Dict[str, Any],
        task_instruction: str,
        logger: RunLogger,
        form_id: str = "UNKNOWN_FORM",
        hypothesis_generator: Optional[SemanticHypothesisGenerator] = None,
        probe_selector: Optional[ProbeSelector] = None,
        graph: Optional[BehavioralGraph] = None,
        replanner: Optional[DynamicReplanner] = None,
        executor: Optional[ActionExecutor] = None,
        llm_provider: Optional[BaseLLMProvider] = None,
        max_steps: int = 40,
        max_probes: int = 12,
        planning_mode: PlanningMode = PlanningMode.P2_STATE_VALIDATED,
        ablation_mode: AblationMode = AblationMode.S5_FULL,
    ):
        super().__init__(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=logger,
            executor=executor,
            max_steps=max_steps,
        )
        self.form_id = form_id
        self.max_probes = max_probes
        self.probe_count = 0
        self.planning_mode = planning_mode
        self.ablation_mode = ablation_mode

        self.llm_provider = llm_provider or MockLLMProvider()
        self.hypothesis_generator = hypothesis_generator or SemanticHypothesisGenerator(
            llm_provider=self.llm_provider
        )
        self.probe_selector = probe_selector or ProbeSelector(logger=self.logger)
        self.graph = graph or BehavioralGraph(form_id=form_id, confirmation_threshold=1)
        self.replanner = replanner or DynamicReplanner(planning_mode=self.planning_mode)
        self.goal_tracker = GoalTracker(user_profile=self.user_profile)

        self.executed_history: List[Dict[str, Any]] = []
        self.stabilizer = StateStabilizer()

    def decide_loop_mode(self, observation: FormObservation) -> AgentLoopMode:
        """
        Decides dynamically between DISCOVERY and EXECUTION modes (Section 10).
        If all goals are satisfied or all remaining goals are AVAILABLE (visible & interactable):
          -> EXECUTION.
        If any remaining goal is BLOCKED (hidden/disabled):
          - If the empirical graph already contains a confirmed/observed precondition to unlock it:
            -> EXECUTION (we have a factual empirical plan).
          - If no empirical path exists to unlock the blocked goal, and probe budget remains:
            -> DISCOVERY.
          - Else:
            -> EXECUTION (will report no feasible plan if completely stuck).
        """
        self.goal_tracker.update_goals(observation)

        if self.goal_tracker.is_all_satisfied():
            return AgentLoopMode.EXECUTION

        blocked_goals = self.goal_tracker.get_blocked_goals()
        if not blocked_goals:
            return AgentLoopMode.EXECUTION

        # If in P0 Reactive mode, discovery probing is disabled
        if self.planning_mode == PlanningMode.P0_REACTIVE:
            return AgentLoopMode.EXECUTION

        # Check if empirical graph already has a path to unlock any blocked goal
        constraints = ConstraintTranslator.translate_graph(self.graph, observation)
        has_empirical_unlock_path = any(
            c.is_applicable
            and c.target_field in blocked_goals
            and c.constraint_type in (ConstraintType.PRECONDITION_REVEAL, ConstraintType.PRECONDITION_ENABLE)
            and c.source_field in observation.fields
            and observation.fields[c.source_field].visible
            and observation.fields[c.source_field].enabled
            for c in constraints
        )

        if has_empirical_unlock_path:
            # We already learned how to unlock it empirically; execute the plan!
            return AgentLoopMode.EXECUTION

        # No empirical path yet: can we explore?
        if self.probe_count < self.max_probes and self.step_count < self.max_steps:
            return AgentLoopMode.DISCOVERY

        return AgentLoopMode.EXECUTION

    async def select_action(self, observation: FormObservation) -> Action:
        """Selects the next action using the dynamic replanner."""
        replan_res = self.replanner.replan(
            observation=observation,
            goal_tracker=self.goal_tracker,
            graph=self.graph,
            executed_history=self.executed_history,
        )
        if replan_res.selected_action:
            return replan_res.selected_action

        # Fallback to no-op or submit if complete
        return Action(
            op="click",
            target="submit_btn",
            value="submit",
            is_safe=False,
            action_type="execution",
            rationale="Fallback submit",
        )

    async def run(self, page: Page) -> bool:
        """
        Executes the closed-loop ASD-Agent loop on a Playwright page.
        Alternates dynamically between DISCOVERY and EXECUTION modes with replanning after every transition.
        """
        self.step_count = 0
        self.probe_count = 0

        while self.step_count < self.max_steps:
            obs = await StateExtractor.extract_observation(page)
            self.goal_tracker.update_goals(obs)

            # Check if task is already complete
            if self.is_task_complete(obs):
                return True

            # Decide DISCOVERY vs EXECUTION
            loop_mode = self.decide_loop_mode(obs)

            if loop_mode == AgentLoopMode.DISCOVERY:
                success = await self._run_discovery_step(page, obs)
                if not success:
                    # Switch to execution mode if discovery has no probes
                    loop_mode = AgentLoopMode.EXECUTION

            if loop_mode == AgentLoopMode.EXECUTION:
                res = await self._run_execution_step(page, obs)
                if res.is_complete:
                    return True
                if res.no_feasible_plan:
                    # No feasible plan available
                    return False

        return False

    async def _run_discovery_step(self, page: Page, obs: FormObservation) -> bool:
        """
        Executes a single active discovery probe (Section 11):
        1. Generates semantic hypotheses (evidence_level = 0).
        2. Selects optimal safe probe via ProbeSelector.
        3. Executes probe in browser.
        4. Incurs state delta, infers empirical effects.
        5. Updates empirical behavioral graph (evidence_level = 1).
        """
        missing_goals = self.goal_tracker.get_blocked_goals()
        req = HypothesisGenerationRequest(
            observation=obs,
            user_profile=self.user_profile,
            target_missing_fields=missing_goals,
            existing_verified_edges=[
                e.evidence_history[0].action  # using existing edges
                for e in self.graph.get_confirmed_edges()
                if e.evidence_history
            ] if False else [],
        )

        hypotheses = await self.hypothesis_generator.generate_hypotheses(req)

        probe_result = self.probe_selector.select_probe(
            observation=obs,
            user_profile=self.user_profile,
            target_missing_fields=missing_goals,
            hypotheses=hypotheses,
            step_count=self.step_count,
            probe_count=self.probe_count,
            max_steps=self.max_steps,
            max_probes=self.max_probes,
            ablation_mode=self.ablation_mode,
        )

        if probe_result is None:
            return False

        probe_action = probe_result.selected_action

        # Phase 11.5 Repair: Execute probe with verified state restoration
        prior_val = obs.fields.get(probe_action.target, None)
        prior_str = prior_val.value if prior_val else ""

        obs_restored, delta, is_verified, obs_probe = await self.executor.execute_and_restore(
            page=page,
            action=probe_action,
            prior_value=prior_str,
            initial_obs=obs,
        )

        # Section 4: Infer empirical effects from deterministic state delta during probe
        inferred_edges = RuleBasedEffectInferer.infer_effects(
            action=probe_action,
            delta=delta,
            before_obs=obs,
            after_obs=obs_probe,
            evidence_level=1,
        )

        # Ingest inferred empirical effects into graph
        for edge_def in inferred_edges:
            self.graph.add_empirical_evidence(
                action=probe_action,
                delta=delta,
                effect=edge_def.effect,
                target=edge_def.target,
                before_obs=obs,
                after_obs=obs_probe,
                step=self.step_count,
                run_id=self.logger.metadata.run_id if self.logger else "ASD_RUN",
                evidence_level=1,
            )

        # Log discovery replan event (Section 26)
        if self.logger:
            self.logger.log_step(
                step=self.step_count,
                obs=obs,
                action=probe_action,
                state_changed=delta.has_semantic_changes(),
                extra_details={
                    "event": "replan",
                    "mode": "DISCOVERY",
                    "probe_count": self.probe_count,
                    "score": probe_result.score,
                    "inferred_effects": [e.effect.value for e in inferred_edges],
                    "ground_truth_accessed": False,
                },
            )

        self.executed_history.append({
            "step": self.step_count,
            "action": probe_action.model_dump(),
            "delta": delta.model_dump(),
            "mode": "DISCOVERY",
        })

        self.step_count += 1
        self.probe_count += 1
        return True

    async def _run_execution_step(self, page: Page, obs: FormObservation) -> ReplanningResult:
        """
        Executes a single dynamic replanning execution step (Section 12):
        1. Ranks candidates, constructs action attribution.
        2. Validates safety.
        3. Executes ONE action in browser.
        4. Observes delta, updates graph if new effect observed.
        5. Returns replanning result.
        """
        replan_res = self.replanner.replan(
            observation=obs,
            goal_tracker=self.goal_tracker,
            graph=self.graph,
            executed_history=self.executed_history,
        )

        if replan_res.no_feasible_plan or replan_res.is_complete:
            if self.logger:
                self.logger.log_step(
                    step=self.step_count,
                    obs=obs,
                    action=Action(op="noop", target="none", value=""),
                    state_changed=False,
                    extra_details={
                        "event": "replan",
                        "mode": "EXECUTION",
                        "no_feasible_plan": replan_res.no_feasible_plan,
                        "is_complete": replan_res.is_complete,
                        "ground_truth_accessed": False,
                    },
                )
            return replan_res

        action = replan_res.selected_action
        if action is None:
            replan_res.no_feasible_plan = True
            return replan_res

        # Safety Guard validation
        all_req_filled = self.goal_tracker.is_all_satisfied()
        is_valid, reason = SafetyGuard.validate_action(
            action, obs, allow_commit=all_req_filled
        )

        if not is_valid:
            if self.logger:
                self.logger.log_invalid_action(self.step_count, action, reason)
            self.step_count += 1
            replan_res.no_feasible_plan = True
            return replan_res

        # Execute action in browser
        obs_after, delta = await self.executor.execute_action(page, action)

        # Infer any side-effects during execution
        if delta.has_semantic_changes():
            inferred_edges = RuleBasedEffectInferer.infer_effects(
                action=action,
                delta=delta,
                before_obs=obs,
                after_obs=obs_after,
                evidence_level=1,
            )
            for edge_def in inferred_edges:
                self.graph.add_empirical_evidence(
                    action=action,
                    delta=delta,
                    effect=edge_def.effect,
                    target=edge_def.target,
                    before_obs=obs,
                    after_obs=obs_after,
                    step=self.step_count,
                    run_id=self.logger.metadata.run_id if self.logger else "ASD_RUN",
                    evidence_level=1,
                )

        # Section 26: Log replan event
        if self.logger:
            self.logger.log_step(
                step=self.step_count,
                obs=obs,
                action=action,
                state_changed=delta.has_semantic_changes(),
                extra_details={
                    "event": "replan",
                    "mode": "EXECUTION",
                    "satisfied_goals": replan_res.satisfied_goals,
                    "remaining_goals": replan_res.remaining_goals,
                    "blocked_goals": replan_res.blocked_goals,
                    "attribution": replan_res.attribution,
                    "ground_truth_accessed": False,
                },
            )

        self.executed_history.append({
            "step": self.step_count,
            "action": action.model_dump(),
            "delta": delta.model_dump(),
            "mode": "EXECUTION",
        })

        self.step_count += 1

        # Check if task is complete on obs_after
        if self.is_task_complete(obs_after):
            replan_res.is_complete = True

        return replan_res

    def is_task_complete(self, observation: FormObservation) -> bool:
        """Determines if the form submission succeeded using standardized detector."""
        return super().is_task_complete(observation)
