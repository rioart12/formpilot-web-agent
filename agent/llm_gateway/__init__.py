"""
LLM Gateway package for Personal Cognitive Agent (Step 19).
Provides safe provider abstractions, memory-guarded local execution,
remote HTTP gateway, privacy firewall, and contract validation.
"""

from agent.llm_gateway.gateway import GatewayContractValidator, LLMGateway, ValidationResult
from agent.llm_gateway.models import LLMPlanOutput, LLMRequest, LLMResponse, LLMRuntimeMode, LLMSubtaskSpec
from agent.llm_gateway.privacy import PrivacyFirewall

__all__ = [
    "LLMGateway",
    "GatewayContractValidator",
    "ValidationResult",
    "LLMRuntimeMode",
    "LLMRequest",
    "LLMResponse",
    "LLMPlanOutput",
    "LLMSubtaskSpec",
    "PrivacyFirewall",
]
