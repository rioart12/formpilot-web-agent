"""
Stage 6: B1 Reactive LLM Agent
Implements Observation -> LLM Reasoning -> Action loop.
Does NOT build a dependency graph, perform causal discovery, or use active probes.
"""

import json
import re
from typing import Dict, Any, List, Optional
from playwright.async_api import Page

from asd_agent.agents.base_agent import BaseAgent
from asd_agent.state.models import Action, FormObservation
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.execution.safety_guard import SafetyGuard
from asd_agent.telemetry.run_logger import RunLogger
from asd_agent.probing.llm_provider import BaseLLMProvider
from asd_agent.observation.state_extractor import StateExtractor


REACTIVE_SYSTEM_PROMPT = """You are a reactive web-form filling assistant (B1 Reactive Baseline).
Your goal is to complete and submit the web form using the provided User Profile.

You operate purely reactively based on what is CURRENTLY visible in the form.
You do NOT know future states or hidden fields.

Given:
1. Current Visible Form Fields (IDs, labels, types, options, values, required status)
2. User Target Profile
3. Task Instruction
4. Bounded Past Interaction History

Return EXACTLY ONE JSON action to execute next:
{
  "action_op": "select" | "fill" | "toggle" | "click" | "clear" | "submit",
  "target_field_id": "<target element id>",
  "value": "<value to enter or select>",
  "rationale": "<brief reason for action>"
}

CRITICAL RULES:
- Only interact with currently VISIBLE and ENABLED fields.
- Use values directly from the User Target Profile.
- If all required fields are filled and form is complete, choose action_op='click' or 'submit' on the submit button.
- Do NOT output any markdown around the JSON.
"""


class ReactiveAgent(BaseAgent):
    """B1 Reactive Baseline Agent: Standard ReAct-style observation-action loop."""

    def __init__(
        self,
        user_profile: Dict[str, Any],
        task_instruction: str,
        logger: RunLogger,
        llm_provider: BaseLLMProvider,
        executor: Optional[ActionExecutor] = None,
        max_steps: int = 40,
        history_length: int = 4,
    ):
        super().__init__(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=logger,
            executor=executor,
            max_steps=max_steps,
        )
        self.llm_provider = llm_provider
        self.history_length = history_length
        self.history: List[Dict[str, Any]] = []

    def _build_prompt(self, observation: FormObservation) -> str:
        visible_fields = []
        for fid, f in observation.fields.items():
            if f.visible:
                opt_str = f", Options: {f.options}" if f.options else ""
                val_str = f", Value: '{f.value}'" if f.value else ", Value: (empty)"
                req_str = " [REQUIRED]" if f.required else ""
                visible_fields.append(
                    f"- ID: {fid} | Label: '{f.label}' | Type: {f.tag}{req_str}{val_str}{opt_str}"
                )

        history_summary = []
        for entry in self.history[-self.history_length:]:
            history_summary.append(
                f"Step {entry['step']}: Action {entry['action']['op']} on '{entry['action']['target']}' "
                f"with value '{entry['action']['value']}'"
            )

        prompt = (
            f"{REACTIVE_SYSTEM_PROMPT}\n\n"
            f"=== TASK INSTRUCTION ===\n{self.task_instruction}\n\n"
            f"=== USER TARGET PROFILE ===\n{json.dumps(self.user_profile, indent=2)}\n\n"
            f"=== CURRENT VISIBLE FIELDS ===\n"
            f"{chr(10).join(visible_fields) if visible_fields else 'None'}\n\n"
            f"=== RECENT INTERACTION HISTORY (LAST {self.history_length} STEPS) ===\n"
            f"{chr(10).join(history_summary) if history_summary else 'No prior actions'}\n\n"
            f"Output the next single JSON action now:"
        )
        return prompt

    def _clean_json(self, text: str) -> Dict[str, Any]:
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\n", "", text)
            text = re.sub(r"\n```$", "", text)
        return json.loads(text.strip())

    async def select_action(self, observation: FormObservation) -> Action:
        prompt = self._build_prompt(observation)
        response_text = await self.llm_provider.generate_text(prompt, temperature=0.0)

        try:
            parsed = self._clean_json(response_text)
            target = parsed.get("target_field_id", "").strip()
            if not target:
                raise ValueError("Target field id is empty in LLM response")
            return Action(
                op=parsed.get("action_op", "fill"),
                target=target,
                value=str(parsed.get("value", "")),
                action_type="execution",
                rationale=parsed.get("rationale", ""),
            )
        except Exception:
            # Fallback: find first visible empty required field matching profile
            for fid, f in observation.fields.items():
                if f.visible and f.required and not f.value:
                    val = str(self.user_profile.get(fid, "default"))
                    return Action(
                        op="select" if f.tag == "select" else "fill",
                        target=fid,
                        value=val,
                        action_type="execution",
                        rationale="Fallback: filling first unpopulated required field",
                    )
            return Action(
                op="click",
                target="submit_btn",
                value="",
                action_type="execution",
                rationale="Fallback submit",
            )

    def is_task_complete(self, observation: FormObservation) -> bool:
        """Standardized completion check inheriting from BaseAgent."""
        return super().is_task_complete(observation)

    async def run(self, page: Page) -> bool:
        self.step_count = 0

        while self.step_count < self.max_steps:
            obs = await StateExtractor.extract_observation(page)

            if self.is_task_complete(obs):
                return True

            # Decide next action
            action = await self.select_action(obs)

            # Safety Guard check: allows commit if all visible required fields are populated
            all_req_filled = all(
                bool(f.value)
                for f in obs.fields.values()
                if f.visible and f.required and f.tag in ("input", "select", "textarea")
            )
            is_valid, reason = SafetyGuard.validate_action(
                action, obs, allow_commit=all_req_filled
            )

            if not is_valid:
                self.logger.log_invalid_action(self.step_count, action, reason)
                self.step_count += 1
                # If invalid action attempted on submit, break or retry
                if "submit" in action.target.lower():
                    break
                continue

            # Execute action
            obs_next, delta = await self.executor.execute_action(page, action)

            # Log step
            self.logger.log_step(
                step=self.step_count,
                obs=obs,
                action=action,
                state_changed=delta.has_semantic_changes(),
            )

            # Record history
            self.history.append({
                "step": self.step_count,
                "action": action.model_dump(),
                "delta": delta.model_dump(),
            })

            self.step_count += 1

            if self.is_task_complete(obs_next):
                return True

        return False
