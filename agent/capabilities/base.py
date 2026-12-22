"""
BaseCapability: the interface every capability must implement.

A capability is a bounded execution environment PersonalBrain can delegate to.
Each capability is responsible for:
- Reporting its availability.
- Accepting an AgentTask and executing it.
- Returning a result dict and a verification dict.
- Emitting structured BrainEvents through the shared EventBus.

Capabilities must NOT call each other directly.
Routing always goes through PersonalBrain → CapabilityRegistry.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple

from agent.brain.models import AgentTask, BrainEvent, CapabilityStatus
from agent.brain.event_bus import EventBus


class BaseCapability(ABC):
    """Abstract capability interface."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier, e.g. 'browser', 'filesystem', 'terminal'."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable one-line description of what this capability does."""

    @property
    @abstractmethod
    def status(self) -> CapabilityStatus:
        """Current availability of this capability."""

    @abstractmethod
    def matches(self, user_input: str) -> bool:
        """
        Returns True if this capability is a plausible match for the given input.
        PersonalBrain calls this during capability selection.
        Does NOT execute anything.
        """

    @abstractmethod
    async def execute(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Execute the task and return (result, verification).

        result:       what actually happened (capability-specific)
        verification: evidence that the result is real (not assumed)

        If status is NOT_IMPLEMENTED, must raise NotImplementedError
        rather than silently returning empty data.
        """
