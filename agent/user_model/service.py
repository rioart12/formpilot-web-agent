"""
UserModelService: Business logic and lifecycle management for the User Model.

Governs state transitions, conflict resolution, scoping boundaries, and retrieval.
Enforces the critical invariant:
INFERRED knowledge can NEVER automatically become CONFIRMED knowledge.
"""

import logging
from typing import Any, Dict, List, Optional

from agent.user_model.models import (
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeScope,
    KnowledgeStatus,
)
from agent.user_model.store import UserModelStore

logger = logging.getLogger("PCA.UserModelService")


class UserModelService:
    """
    Service layer for managing the User Model knowledge lifecycle.
    """

    def __init__(self, store: Optional[UserModelStore] = None):
        self.store = store or UserModelStore()

    # -----------------------------------------------------------------------
    # Ingestion & Lifecycle Creation
    # -----------------------------------------------------------------------

    def add_observed(
        self,
        key: str,
        value: Any,
        category: KnowledgeCategory = KnowledgeCategory.PREFERENCE,
        scope: KnowledgeScope = KnowledgeScope.USER,
        scope_id: Optional[str] = None,
        source: str = "direct_observation",
        evidence: Optional[List[str]] = None,
    ) -> KnowledgeItem:
        """
        Record a directly observed behavior or interaction.
        Status: OBSERVED.
        """
        item = KnowledgeItem(
            key=key,
            value=value,
            category=category,
            scope=scope,
            scope_id=scope_id,
            status=KnowledgeStatus.OBSERVED,
            confidence=0.8,
            source=source,
            evidence=evidence or [],
        )
        self.store.save(item)
        logger.info("Recorded OBSERVED knowledge [%s]: %s = %s", item.id, key, value)
        return item

    def propose_inferred(
        self,
        key: str,
        value: Any,
        category: KnowledgeCategory = KnowledgeCategory.PREFERENCE,
        scope: KnowledgeScope = KnowledgeScope.USER,
        scope_id: Optional[str] = None,
        confidence: float = 0.6,
        source: str = "pattern_detection",
        evidence: Optional[List[str]] = None,
    ) -> KnowledgeItem:
        """
        Record an inferred hypothesis or pattern.
        Status: INFERRED.
        This item CANNOT be used as an authoritative preference without confirmation.
        """
        item = KnowledgeItem(
            key=key,
            value=value,
            category=category,
            scope=scope,
            scope_id=scope_id,
            status=KnowledgeStatus.INFERRED,
            confidence=min(max(confidence, 0.0), 0.9),  # Inferred confidence is capped below 1.0
            source=source,
            evidence=evidence or [],
        )
        self.store.save(item)
        logger.info("Recorded INFERRED knowledge [%s]: %s = %s (confidence=%.2f)", item.id, key, value, item.confidence)
        return item

    def promote_to_candidate(
        self,
        item_id: str,
        reason: str = "Repeated pattern ready for user confirmation",
    ) -> KnowledgeItem:
        """
        Promote an OBSERVED or INFERRED item to a CANDIDATE awaiting user confirmation.
        """
        item = self.store.get(item_id)
        if not item:
            raise KeyError(f"Knowledge item with ID {item_id} not found.")

        if item.status == KnowledgeStatus.CONFIRMED:
            raise ValueError(f"Item {item_id} is already CONFIRMED.")
        if item.status == KnowledgeStatus.SUPERSEDED:
            raise ValueError(f"Item {item_id} is SUPERSEDED and cannot become a candidate.")

        item.status = KnowledgeStatus.CANDIDATE
        if reason:
            item.evidence.append(f"promoted_to_candidate: {reason}")
        self.store.save(item)
        logger.info("Promoted knowledge [%s] to CANDIDATE: %s = %s", item.id, item.key, item.value)
        return item

    def confirm_candidate(
        self,
        item_id: str,
        source: str = "explicit_user_confirmation",
    ) -> KnowledgeItem:
        """
        Explicitly confirm a CANDIDATE knowledge item.

        CRITICAL SAFETY RULE:
        An INFERRED item CANNOT be confirmed directly without first being promoted
        to a CANDIDATE. This guarantees that unreviewed guesses cannot become
        authoritative preferences.
        """
        item = self.store.get(item_id)
        if not item:
            raise KeyError(f"Knowledge item with ID {item_id} not found.")

        if item.status == KnowledgeStatus.INFERRED:
            raise ValueError(
                f"Cannot directly confirm INFERRED knowledge [{item_id}]. "
                "It must first be promoted to CANDIDATE and presented for user review."
            )

        if item.status not in (KnowledgeStatus.CANDIDATE, KnowledgeStatus.OBSERVED):
            if item.status == KnowledgeStatus.CONFIRMED:
                return item
            raise ValueError(f"Cannot confirm knowledge item with status {item.status.value}.")

        # Check for conflicts with existing CONFIRMED items with the same (key, scope, scope_id)
        existing_confirmed = self.get_confirmed(key=item.key, scope=item.scope, scope_id=item.scope_id)
        if existing_confirmed and existing_confirmed.id != item.id:
            # Supersede the old confirmed item
            self.supersede(old_id=existing_confirmed.id, new_id=item.id)
            item.supersedes = existing_confirmed.id

        item.status = KnowledgeStatus.CONFIRMED
        item.confidence = 1.0
        item.source = source
        item.evidence.append(f"confirmed_by: {source}")
        self.store.save(item)
        logger.info("CONFIRMED knowledge [%s]: %s = %s", item.id, item.key, item.value)
        return item

    def add_confirmed(
        self,
        key: str,
        value: Any,
        category: KnowledgeCategory = KnowledgeCategory.PREFERENCE,
        scope: KnowledgeScope = KnowledgeScope.USER,
        scope_id: Optional[str] = None,
        source: str = "explicit_user_statement",
        evidence: Optional[List[str]] = None,
    ) -> KnowledgeItem:
        """
        Directly record explicit user instructions as CONFIRMED knowledge.
        Handles conflicts by superseding previous confirmed knowledge for the same key & scope.
        """
        existing_confirmed = self.get_confirmed(key=key, scope=scope, scope_id=scope_id)

        item = KnowledgeItem(
            key=key,
            value=value,
            category=category,
            scope=scope,
            scope_id=scope_id,
            status=KnowledgeStatus.CONFIRMED,
            confidence=1.0,
            source=source,
            evidence=evidence or [f"explicit_statement: {source}"],
        )

        if existing_confirmed:
            self.supersede(old_id=existing_confirmed.id, new_id=item.id)
            item.supersedes = existing_confirmed.id

        self.store.save(item)
        logger.info("Recorded explicit CONFIRMED knowledge [%s]: %s = %s", item.id, key, value)
        return item

    def supersede(self, old_id: str, new_id: str) -> None:
        """
        Transition an existing knowledge item to SUPERSEDED.
        """
        old_item = self.store.get(old_id)
        if not old_item:
            return
        old_item.status = KnowledgeStatus.SUPERSEDED
        old_item.evidence.append(f"superseded_by: {new_id}")
        self.store.save(old_item)
        logger.info("SUPERSEDED knowledge [%s] by [%s]", old_id, new_id)

    # -----------------------------------------------------------------------
    # Retrieval & Queries
    # -----------------------------------------------------------------------

    def get_item(self, item_id: str) -> Optional[KnowledgeItem]:
        """Fetch a single knowledge item by ID."""
        return self.store.get(item_id)

    def get_confirmed(
        self,
        key: str,
        scope: KnowledgeScope = KnowledgeScope.USER,
        scope_id: Optional[str] = None,
    ) -> Optional[KnowledgeItem]:
        """
        Retrieve the active CONFIRMED knowledge item for a specific key and scope.
        """
        for item in self.store.list_all():
            if (
                item.key == key
                and item.status == KnowledgeStatus.CONFIRMED
                and item.scope == scope
                and item.scope_id == scope_id
            ):
                return item
        return None

    def list_items(
        self,
        status: Optional[KnowledgeStatus] = None,
        category: Optional[KnowledgeCategory] = None,
        scope: Optional[KnowledgeScope] = None,
    ) -> List[KnowledgeItem]:
        """
        List items matching the given filters.
        """
        results = self.store.list_all()
        if status is not None:
            results = [i for i in results if i.status == status]
        if category is not None:
            results = [i for i in results if i.category == category]
        if scope is not None:
            results = [i for i in results if i.scope == scope]
        return results

    def list_by_category(self, category: KnowledgeCategory) -> List[KnowledgeItem]:
        """Convenience method to list items by category."""
        return self.list_items(category=category)

    def list_by_scope(self, scope: KnowledgeScope, scope_id: Optional[str] = None) -> List[KnowledgeItem]:
        """Convenience method to list items by scope."""
        items = self.list_items(scope=scope)
        if scope_id is not None:
            items = [i for i in items if i.scope_id == scope_id]
        return items

    def find_relevant(
        self,
        query_text: str,
        scope: Optional[KnowledgeScope] = None,
        scope_id: Optional[str] = None,
        confirmed_only: bool = True,
    ) -> List[KnowledgeItem]:
        """
        Find knowledge items relevant to the query text.

        Enforces isolation between USER and ENVIRONMENT scopes:
        - If scope is None or USER, ONLY returns USER-scoped items (environment knowledge does NOT leak).
        - If scope is ENVIRONMENT, returns ENVIRONMENT items matching scope_id, PLUS general USER items.
        """
        query_lower = query_text.lower()
        items = self.store.list_all()

        if confirmed_only:
            items = [i for i in items if i.status == KnowledgeStatus.CONFIRMED]

        # Scope filtering:
        if scope == KnowledgeScope.ENVIRONMENT:
            # Include items for this specific environment, plus universal USER items
            items = [
                i for i in items
                if (i.scope == KnowledgeScope.ENVIRONMENT and (scope_id is None or i.scope_id == scope_id))
                or (i.scope == KnowledgeScope.USER)
            ]
        elif scope is not None:
            items = [i for i in items if i.scope == scope and (scope_id is None or i.scope_id == scope_id)]
        else:
            # Universal / generic search: ONLY universal USER scope allowed!
            items = [i for i in items if i.scope == KnowledgeScope.USER]

        # Lexical matching on key, value, category, or evidence
        relevant: List[KnowledgeItem] = []
        # Tokenize query for matching
        tokens = [t for t in query_lower.replace("_", " ").split() if len(t) > 2]

        for item in items:
            key_text = item.key.lower().replace("_", " ")
            val_text = str(item.value).lower().replace("_", " ")
            category_text = item.category.value.lower()

            # Exact key match or substring in query
            if item.key.lower() in query_lower or key_text in query_lower:
                relevant.append(item)
                continue

            # Token overlap
            item_text = f"{key_text} {val_text} {category_text}"
            if any(token in item_text for token in tokens):
                relevant.append(item)

        return relevant
