"""
ExperienceService: Lifecycle and explainable retrieval engine for Experience Memory.

Implements deterministic candidate registration, validation, usage tracking,
conflict supersession, and explainable scoring retrieval.
Enforces strict environment isolation: environment-specific knowledge never
leaks into universal queries.
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from agent.experience.models import (
    ExperienceRecord,
    ExperienceScope,
    ExperienceStatus,
)
from agent.experience.store import ExperienceStore

logger = logging.getLogger("PCA.ExperienceService")


class ExperienceService:
    """
    Manages the lifecycle and deterministic retrieval of ExperienceRecord items.
    """

    def __init__(self, store: Optional[ExperienceStore] = None):
        self.store = store or ExperienceStore()

    # -----------------------------------------------------------------------
    # Lifecycle Management
    # -----------------------------------------------------------------------

    def create_candidate(self, record: ExperienceRecord) -> ExperienceRecord:
        """
        Registers an experience in the store. Defaults status to CANDIDATE if not already set.
        """
        if not record.status:
            record.status = ExperienceStatus.CANDIDATE
        self.store.save(record)
        logger.info("Created experience [%s] with status %s for signature '%s'", record.id, record.status.value, record.task_signature)
        return record

    def get_experience(self, exp_id: str) -> Optional[ExperienceRecord]:
        """Fetch a single experience by ID."""
        return self.store.get(exp_id)

    def validate_experience(self, exp_id: str, source: str = "validation_check") -> ExperienceRecord:
        """
        Transitions an experience from CANDIDATE to VALIDATED.
        """
        exp = self.store.get(exp_id)
        if not exp:
            raise KeyError(f"Experience with ID {exp_id} not found.")
        if exp.status == ExperienceStatus.SUPERSEDED:
            raise ValueError(f"Cannot validate SUPERSEDED experience {exp_id}.")

        exp.status = ExperienceStatus.VALIDATED
        exp.evidence.append(f"validated_by: {source}")
        self.store.save(exp)
        logger.info("Experience [%s] transitioned to VALIDATED", exp.id)
        return exp

    def confirm_experience(self, exp_id: str, source: str = "user_confirmation") -> ExperienceRecord:
        """
        Transitions an experience to CONFIRMED.
        Supersedes any older conflicting experiences sharing the same signature and scope.
        """
        exp = self.store.get(exp_id)
        if not exp:
            raise KeyError(f"Experience with ID {exp_id} not found.")

        # Resolve conflicts with existing confirmed or active experiences with same signature and scope
        for other in self.store.list_all():
            if (
                other.id != exp.id
                and other.task_signature == exp.task_signature
                and other.scope == exp.scope
                and other.scope_id == exp.scope_id
                and other.status in (ExperienceStatus.CONFIRMED, ExperienceStatus.VALIDATED, ExperienceStatus.CANDIDATE)
            ):
                self.supersede(old_id=other.id, new_id=exp.id)
                exp.supersedes = other.id

        exp.status = ExperienceStatus.CONFIRMED
        exp.confidence = 1.0
        exp.evidence.append(f"confirmed_by: {source}")
        self.store.save(exp)
        logger.info("Experience [%s] transitioned to CONFIRMED", exp.id)
        return exp

    def record_usage(self, exp_id: str) -> None:
        """
        Increments usage counter and updates recency timestamp when an experience
        is applied in task planning.
        """
        exp = self.store.get(exp_id)
        if exp:
            exp.record_use()
            self.store.save(exp)

    def supersede(self, old_id: str, new_id: str) -> None:
        """
        Marks an older experience as SUPERSEDED by a newer one while keeping it persisted
        for audit history.
        """
        old_exp = self.store.get(old_id)
        if not old_exp:
            return
        old_exp.status = ExperienceStatus.SUPERSEDED
        old_exp.evidence.append(f"superseded_by: {new_id}")
        self.store.save(old_exp)
        logger.info("SUPERSEDED experience [%s] by [%s]", old_id, new_id)

    def list_experiences(
        self,
        status: Optional[ExperienceStatus] = None,
        scope: Optional[ExperienceScope] = None,
    ) -> List[ExperienceRecord]:
        """List experiences filtered by status and/or scope."""
        records = self.store.list_all()
        if status is not None:
            records = [r for r in records if r.status == status]
        if scope is not None:
            records = [r for r in records if r.scope == scope]
        return records

    # -----------------------------------------------------------------------
    # Deterministic Explainable Retrieval
    # -----------------------------------------------------------------------

    def compute_score(
        self,
        record: ExperienceRecord,
        task_signature: str,
        task_description: str,
        scope: Optional[ExperienceScope] = None,
        scope_id: Optional[str] = None,
    ) -> float:
        """
        Computes a deterministic, explainable relevance score between 0.0 and 1.0.

        Scoring Weights:
        1. Task Similarity (0.0 to 0.40):
           - Signature match: +0.20
           - Keyword overlap in description & lessons: up to +0.20
        2. Scope & Environment Match (-1.0 to +0.25):
           - Exact scope match or universal USER scope: +0.20
           - Environment match (when scope=ENVIRONMENT and scope_id matches): +0.25
           - Environment mismatch (environment experience queried in universal context or wrong domain): -1.0 (strict isolation)
        3. Status Weight (-1.0 to +0.10):
           - CONFIRMED: +0.10
           - VALIDATED: +0.07
           - CANDIDATE: +0.03
           - STALE: -0.20
           - SUPERSEDED: -1.0 (disqualified from active retrieval)
        4. Confidence Weight (0.0 to +0.10):
           - 0.10 * record.confidence
        5. Recency Bonus (0.0 to +0.05):
           - Based on creation/usage within the last 7 days
        6. Reuse Bonus (0.0 to +0.10):
           - min(0.10, 0.02 * use_count)
        """
        # Disqualify superseded experiences from active retrieval
        if record.status == ExperienceStatus.SUPERSEDED:
            return -1.0

        score = 0.0

        # --- 1. Task Similarity ---
        sig_a = record.task_signature.lower().strip()
        sig_b = task_signature.lower().strip()
        if sig_a == sig_b and sig_a:
            score += 0.20
        elif any(part in sig_b for part in sig_a.split("_") if len(part) > 3):
            score += 0.10

        desc_tokens = set(re.findall(r"\w{3,}", task_description.lower()))
        exp_text = f"{record.task_description} {' '.join(record.lessons)}".lower()
        exp_tokens = set(re.findall(r"\w{3,}", exp_text))

        if desc_tokens and exp_tokens:
            overlap = len(desc_tokens.intersection(exp_tokens))
            ratio = overlap / max(len(desc_tokens), 1)
            score += min(0.20, ratio * 0.20)

        # --- 2. Scope & Environment Match ---
        if record.scope == ExperienceScope.ENVIRONMENT:
            # Environment experiences MUST be strictly isolated
            if scope == ExperienceScope.ENVIRONMENT and (scope_id is None or record.scope_id == scope_id):
                score += 0.25
            else:
                # Quirk for website X must NEVER be used for generic tasks or website Y
                return -1.0
        elif record.scope == ExperienceScope.USER:
            score += 0.20
        elif scope is not None and record.scope == scope:
            score += 0.20
        else:
            score += 0.10

        # --- 3. Status Weight ---
        if record.status == ExperienceStatus.CONFIRMED:
            score += 0.10
        elif record.status == ExperienceStatus.VALIDATED:
            score += 0.07
        elif record.status == ExperienceStatus.CANDIDATE:
            score += 0.03
        elif record.status == ExperienceStatus.STALE:
            score -= 0.20

        # --- 4. Confidence Weight ---
        score += min(0.10, max(0.0, record.confidence * 0.10))

        # --- 5. Recency Bonus ---
        age_seconds = time.time() - record.updated_at
        if age_seconds < 86400 * 7:  # within 7 days
            score += 0.05
        elif age_seconds < 86400 * 30:
            score += 0.02

        # --- 6. Reuse Bonus ---
        score += min(0.10, record.use_count * 0.02)

        return max(0.0, min(1.0, score))

    def find_relevant(
        self,
        task_signature: str,
        task_description: str,
        context: Optional[Dict[str, Any]] = None,
        scope: Optional[ExperienceScope] = None,
        scope_id: Optional[str] = None,
        min_score: float = 0.35,
    ) -> List[Tuple[ExperienceRecord, float]]:
        """
        Find and rank all experiences relevant to the target task.
        Returns a list of (ExperienceRecord, score) tuples sorted descending by score.
        """
        scored: List[Tuple[ExperienceRecord, float]] = []

        for record in self.store.list_all():
            score = self.compute_score(
                record=record,
                task_signature=task_signature,
                task_description=task_description,
                scope=scope,
                scope_id=scope_id,
            )
            if score >= min_score:
                scored.append((record, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored
