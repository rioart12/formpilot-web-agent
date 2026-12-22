"""
agent.orchestrator  -  Step 10: End-to-End Personal Agent Orchestration.

Provides artifact handoff between subgoals and user-facing operational traces.
Does not replace PersonalBrain or AdaptiveController.
"""

from agent.orchestrator.artifact_bus import ArtifactBus
from agent.orchestrator.operational_trace import OperationalTrace, TraceEntry, TraceStatus

__all__ = [
    "ArtifactBus",
    "OperationalTrace",
    "TraceEntry",
    "TraceStatus",
]
