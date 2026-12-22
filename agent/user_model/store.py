"""
JSON-backed persistence store for the User Model.

Provides transparent, file-based persistence for KnowledgeItem records.
No vector databases or external services. Simple, human-readable, and testable.
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

from agent.user_model.models import KnowledgeItem

logger = logging.getLogger("PCA.UserModelStore")

DEFAULT_STORAGE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "user_model.json"


class UserModelStore:
    """
    Manages loading and saving KnowledgeItem objects to a local JSON file.
    """

    def __init__(self, storage_path: Optional[Path] = None):
        self.storage_path = storage_path or DEFAULT_STORAGE_PATH
        self._cache: Dict[str, KnowledgeItem] = {}
        self._ensure_storage_dir()
        self.reload()

    def _ensure_storage_dir(self) -> None:
        """Ensures that the directory containing the JSON store exists."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def reload(self) -> None:
        """Reloads all items from the JSON file into memory."""
        self._cache.clear()
        if not self.storage_path.exists():
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                if isinstance(raw_data, list):
                    for item_dict in raw_data:
                        try:
                            item = KnowledgeItem.model_validate(item_dict)
                            self._cache[item.id] = item
                        except Exception as e:
                            logger.error("Failed to parse KnowledgeItem from JSON: %s", e)
                elif isinstance(raw_data, dict):
                    for item_id, item_dict in raw_data.items():
                        try:
                            item = KnowledgeItem.model_validate(item_dict)
                            self._cache[item.id] = item
                        except Exception as e:
                            logger.error("Failed to parse KnowledgeItem %s: %s", item_id, e)
            logger.debug("Loaded %d knowledge items from %s", len(self._cache), self.storage_path)
        except Exception as e:
            logger.error("Error reading user model store from %s: %s", self.storage_path, e)

    def save_all(self) -> None:
        """Flushes the current in-memory cache to the JSON file atomically."""
        self._ensure_storage_dir()
        temp_path = self.storage_path.with_suffix(".tmp")
        try:
            serialized = [item.model_dump() for item in self._cache.values()]
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(serialized, f, indent=2, ensure_ascii=False)
            # Atomic replacement
            os.replace(temp_path, self.storage_path)
            logger.debug("Saved %d knowledge items to %s", len(self._cache), self.storage_path)
        except Exception as e:
            logger.error("Failed to save user model store to %s: %s", self.storage_path, e)
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except Exception:
                    pass
            raise

    def get(self, item_id: str) -> Optional[KnowledgeItem]:
        """Retrieve a single KnowledgeItem by ID."""
        return self._cache.get(item_id)

    def save(self, item: KnowledgeItem) -> None:
        """Save or update a single KnowledgeItem and persist to disk."""
        item.touch()
        self._cache[item.id] = item
        self.save_all()

    def delete(self, item_id: str) -> bool:
        """Delete an item by ID and persist to disk."""
        if item_id in self._cache:
            del self._cache[item_id]
            self.save_all()
            return True
        return False

    def list_all(self) -> List[KnowledgeItem]:
        """Return a list of all knowledge items in the store."""
        return list(self._cache.values())

    def clear(self) -> None:
        """Removes all items from cache and deletes the storage file if it exists."""
        self._cache.clear()
        if self.storage_path.exists():
            try:
                self.storage_path.unlink()
            except Exception as e:
                logger.warning("Could not delete store file %s: %s", self.storage_path, e)
