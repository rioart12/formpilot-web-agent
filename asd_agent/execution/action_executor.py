"""
Playwright Action Executor
Executes validated browser operations, awaits stabilization, and verifies semantic state restoration.
"""

from typing import Tuple, Optional
from playwright.async_api import Page

from asd_agent.state.models import Action, FormObservation, StateDelta
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine


class ActionExecutor:
    """Dispatches actions to Playwright and retrieves stable observations."""

    def __init__(self, stabilizer: Optional[StateStabilizer] = None):
        self.stabilizer = stabilizer or StateStabilizer()

    def _get_selector(self, target: str) -> str:
        """Ensures target identifier is a valid CSS selector."""
        target = target.strip()
        if target.startswith("#") or target.startswith("[") or target.startswith("."):
            return target
        return f"#{target}"

    async def execute_action(
        self, page: Page, action: Action
    ) -> Tuple[FormObservation, StateDelta]:
        """Executes action, awaits stabilization, and returns new observation and delta."""
        selector = self._get_selector(action.target)
        op_lower = action.op.lower()

        # Prior observation
        from asd_agent.observation.state_extractor import StateExtractor
        obs_before = await StateExtractor.extract_observation(page)

        # Dispatch Playwright action
        if op_lower == "select":
            await page.select_option(selector, action.value)
        elif op_lower == "fill":
            await page.fill(selector, action.value)
        elif op_lower in ("toggle", "check"):
            if action.value in ("false", "off", "0", ""):
                await page.uncheck(selector)
            else:
                await page.check(selector)
        elif op_lower == "clear":
            await page.fill(selector, "")
        elif op_lower in ("click", "submit"):
            await page.click(selector)
        else:
            raise ValueError(f"Unsupported action operation: '{action.op}'")

        # Await stabilization (respects Section 18)
        obs_after = await self.stabilizer.wait_for_stabilization(page)
        delta = StateDeltaEngine.compute_delta(obs_before, obs_after)

        return obs_after, delta

    async def execute_and_restore(
        self,
        page: Page,
        action: Action,
        prior_value: str,
        initial_obs: FormObservation,
    ) -> Tuple[FormObservation, StateDelta, bool, FormObservation]:
        """
        Executes an exploratory action and immediately attempts restoration.
        Returns: (restored_obs, exploration_delta, is_restoration_verified, obs_explored)
        """
        # 1. Execute exploratory action
        obs_explored, delta_explored = await self.execute_action(page, action)

        # 2. Build restoration action
        restore_action = Action(
            op="fill" if action.op == "fill" else ("select" if action.op == "select" else "toggle"),
            target=action.target,
            value=prior_value,
            action_type="restoration",
            rationale=f"Restore prior value '{prior_value}' after probe",
        )

        # 3. Execute restoration
        obs_restored, _ = await self.execute_action(page, restore_action)

        # 4. Semantic Restoration Verification: d(S_restored, S_initial) <= epsilon
        delta_restore_check = StateDeltaEngine.compute_delta(initial_obs, obs_restored)
        has_structural_changes = delta_restore_check.has_semantic_changes()

        # 5. Target Field Value Verification: ensure target field value equals initial baseline
        target_fid = action.target
        f_init = initial_obs.fields.get(target_fid)
        f_rest = obs_restored.fields.get(target_fid)
        val_restored = True
        if f_init and f_rest:
            val_restored = (f_init.value == f_rest.value)

        is_verified = (not has_structural_changes) and val_restored

        return obs_restored, delta_explored, is_verified, obs_explored
