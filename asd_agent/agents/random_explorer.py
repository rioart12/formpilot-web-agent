"""
Stage 7: B3 Random Exploration Baseline Agent
Explores randomly among legal safe actions without causal learning or intelligent acquisition.
Answers: "Does exploration alone help without state-effect reasoning?"
"""

import random
from typing import Dict, Any, List, Optional, Tuple
from playwright.async_api import Page

from asd_agent.agents.base_agent import BaseAgent
from asd_agent.state.models import Action, FormObservation
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.execution.safety_guard import SafetyGuard
from asd_agent.telemetry.run_logger import RunLogger
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.state.state_delta import StateDeltaEngine


class RandomExplorationAgent(BaseAgent):
    """B3 Random Explorer: Explores safe candidate actions randomly with verified restoration."""

    def __init__(
        self,
        user_profile: Dict[str, Any],
        task_instruction: str,
        logger: RunLogger,
        random_seed: int = 42,
        executor: Optional[ActionExecutor] = None,
        max_steps: int = 40,
        max_exploration_actions: int = 12,
    ):
        super().__init__(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=logger,
            executor=executor,
            max_steps=max_steps,
        )
        self.random_seed = random_seed
        self.rng = random.Random(random_seed)
        self.max_exploration_actions = max_exploration_actions
        self.exploration_count = 0
        self.probe_count = 0
        self.restoration_failures = 0

    def generate_safe_candidate_actions(self, observation: FormObservation) -> List[Action]:
        """Generates legal, non-destructive candidate actions from current visible controls."""
        candidates: List[Action] = []

        for fid, f in observation.fields.items():
            if not f.visible or not f.enabled:
                continue

            # Skip buttons and submit controls from candidate exploratory targets
            if f.tag == "button" or "submit" in fid.lower():
                continue

            if f.tag == "select" and f.options:
                # Propose selecting alternative options
                for opt in f.options:
                    if opt != f.value and opt != "":
                        candidates.append(
                            Action(
                                op="select",
                                target=fid,
                                value=opt,
                                action_type="exploration",
                                rationale="Random probe: alternative dropdown option",
                            )
                        )
            elif f.tag == "input":
                role_lower = f.role.lower()
                if "checkbox" in role_lower or "checkbox" in f.selector or "checkbox" in fid.lower():
                    new_val = "off" if f.value else "on"
                    candidates.append(
                        Action(
                            op="toggle",
                            target=fid,
                            value=new_val,
                            action_type="exploration",
                            rationale="Random probe: toggle checkbox",
                        )
                    )
                elif "number" in role_lower or any(w in fid.lower() for w in ["amount", "income", "age", "year", "limit"]):
                    candidates.append(
                        Action(
                            op="fill",
                            target=fid,
                            value="1000",
                            action_type="exploration",
                            rationale="Random probe: numeric fill",
                        )
                    )
                else:
                    # Non-destructive test probe
                    candidates.append(
                        Action(
                            op="fill",
                            target=fid,
                            value="TestProbe",
                            action_type="exploration",
                            rationale="Random probe: arbitrary text fill",
                        )
                    )

        return candidates

    async def select_action(self, observation: FormObservation) -> Action:
        """
        Selects next action:
        If within exploration budget, picks randomly from safe candidates.
        Otherwise, falls back to direct execution of remaining target profile fields.
        """
        if self.exploration_count < self.max_exploration_actions:
            candidates = self.generate_safe_candidate_actions(observation)
            if candidates:
                # Random selection with NO information gain or uncertainty reduction
                chosen = self.rng.choice(candidates)
                return chosen

        # Exploitation fallback: fill first visible required empty field using profile
        for fid, f in observation.fields.items():
            if f.visible and f.enabled and not f.value:
                val = str(self.user_profile.get(fid, ""))
                if val:
                    return Action(
                        op="select" if f.tag == "select" else "fill",
                        target=fid,
                        value=val,
                        action_type="execution",
                        rationale="Goal execution from user profile",
                    )

        # Final submit if all fields filled
        return Action(
            op="click",
            target="submit_btn",
            value="",
            action_type="execution",
            rationale="Final task submission",
        )

    def is_task_complete(self, observation: FormObservation) -> bool:
        """Standardized completion check inheriting from BaseAgent."""
        return super().is_task_complete(observation)

    async def run(self, page: Page) -> bool:
        self.step_count = 0
        self.exploration_count = 0

        while self.step_count < self.max_steps:
            obs = await StateExtractor.extract_observation(page)

            if self.is_task_complete(obs):
                return True

            action = await self.select_action(obs)

            # Safety Guard check
            allow_commit = (self.exploration_count >= self.max_exploration_actions)
            is_valid, reason = SafetyGuard.validate_action(action, obs, allow_commit=allow_commit)

            if not is_valid:
                self.logger.log_invalid_action(self.step_count, action, reason)
                self.step_count += 1
                continue

            if action.action_type == "exploration":
                # Exploration with state restoration
                prior_val = obs.fields.get(action.target, None)
                prior_str = prior_val.value if prior_val else ""

                obs_restored, delta_explored, is_verified, _ = await self.executor.execute_and_restore(
                    page=page,
                    action=action,
                    prior_value=prior_str,
                    initial_obs=obs,
                )

                self.logger.log_step(
                    step=self.step_count,
                    obs=obs,
                    action=action,
                    state_changed=delta_explored.has_semantic_changes(),
                )

                # Log restoration action step
                restore_action = Action(
                    op="fill" if action.op == "fill" else ("select" if action.op == "select" else "toggle"),
                    target=action.target,
                    value=prior_str,
                    action_type="restoration",
                    rationale=f"Restore prior value '{prior_str}' after probe",
                )
                self.logger.log_step(
                    step=self.step_count + 1,
                    obs=obs_restored,
                    action=restore_action,
                    state_changed=not is_verified,
                    extra_details={"restoration_verified": is_verified},
                )

                self.step_count += 2  # Exploration action + Restoration action
                self.exploration_count += 1
                self.probe_count += 1

                if not is_verified:
                    self.restoration_failures += 1
            else:
                # Standard goal execution step
                obs_next, delta = await self.executor.execute_action(page, action)
                self.logger.log_step(
                    step=self.step_count,
                    obs=obs,
                    action=action,
                    state_changed=delta.has_semantic_changes(),
                )
                self.step_count += 1

                if self.is_task_complete(obs_next):
                    return True

        return False
