"""
Base Agent Interface
Defines the common execution interface for benchmark agents.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from playwright.async_api import Page

from asd_agent.state.models import Action, FormObservation
from asd_agent.execution.action_executor import ActionExecutor
from asd_agent.execution.safety_guard import SafetyGuard
from asd_agent.telemetry.run_logger import RunLogger


class BaseAgent(ABC):
    """Abstract Base Agent for DynamicFormBench."""

    def __init__(
        self,
        user_profile: Dict[str, Any],
        task_instruction: str,
        logger: RunLogger,
        executor: Optional[ActionExecutor] = None,
        max_steps: int = 40,
    ):
        self.user_profile = user_profile
        self.task_instruction = task_instruction
        self.logger = logger
        self.executor = executor or ActionExecutor()
        self.max_steps = max_steps
        self.step_count = 0
        self.probe_count = 0

    @abstractmethod
    async def select_action(self, observation: FormObservation) -> Action:
        """Selects the next action given the current observation."""
        pass

    @abstractmethod
    async def run(self, page: Page) -> bool:
        """Executes the agent loop on a Playwright page until completion or budget limit."""
        pass

    def is_task_complete(self, observation: FormObservation) -> bool:
        """
        Standard task completion detector shared across all agents.
        Enforces that error or requirement banners are never mistaken for success.
        """
        error_indicators = ["error", "failed", "rejected", "denied", "please", "invalid", "missing", "mandate", "require"]
        success_indicators = [
            "success",
            "submitted",
            "approved",
            "confirmed",
            "registered",
            "verified",
            "authorization granted",
            "saved",
        ]

        for alert in observation.active_alerts:
            a_lower = alert.lower()
            # If the alert indicates failure, error, or prompt to complete, ignore it
            if any(err in a_lower for err in error_indicators):
                continue
            if any(succ in a_lower for succ in success_indicators):
                return True

        status_field = observation.fields.get("submission_status")
        if status_field and status_field.visible:
            val_lower = (status_field.value or "").lower()
            if not any(err in val_lower for err in error_indicators) and any(
                succ in val_lower for succ in success_indicators
            ):
                return True

        return False
