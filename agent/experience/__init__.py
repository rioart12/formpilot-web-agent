"""
Experience Engine package for Personal Cognitive Agent (PCA) - Step 4.

Provides structured Experience Memory derived from actual task interactions:
reflection, candidate generation, deterministic retrieval, and cross-environment isolation.
"""

from agent.experience.models import (
    ExperienceRecord,
    ExperienceScope,
    ExperienceStatus,
    FeedbackType,
    UserFeedback,
)
from agent.experience.reflection import ReflectionEngine
from agent.experience.service import ExperienceService
from agent.experience.store import ExperienceStore

__all__ = [
    "ExperienceRecord",
    "ExperienceStatus",
    "ExperienceScope",
    "FeedbackType",
    "UserFeedback",
    "ExperienceStore",
    "ExperienceService",
    "ReflectionEngine",
]
