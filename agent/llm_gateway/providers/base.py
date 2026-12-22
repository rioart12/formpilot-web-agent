"""
Base provider interface for PCA LLM Gateway.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict

from agent.llm_gateway.models import LLMRequest, LLMResponse


class BaseLLMProvider(ABC):
    """
    Abstract base class for LLM inference providers.
    All providers must implement generate_plan and availability checks.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier name."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider is configured and operational."""
        pass

    @abstractmethod
    async def generate_plan(self, request: LLMRequest) -> LLMResponse:
        """
        Generates a structured multi-subtask plan from user natural language prompt.
        """
        pass

    def get_status(self) -> Dict[str, Any]:
        """Returns current operational status and telemetry for diagnostics."""
        return {
            "name": self.name,
            "available": self.is_available(),
        }
