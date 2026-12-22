"""
User Model Package for Personal Cognitive Agent (PCA) - Step 3.

Provides structured, persistent representations of knowledge about the user:
preferences, projects, goals, habits, workflows, constraints, and safety preferences.
"""

from agent.user_model.models import (
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeScope,
    KnowledgeStatus,
)
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore

__all__ = [
    "KnowledgeItem",
    "KnowledgeStatus",
    "KnowledgeCategory",
    "KnowledgeScope",
    "UserModelStore",
    "UserModelService",
]
