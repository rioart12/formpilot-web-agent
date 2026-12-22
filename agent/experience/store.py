"""
JSON-backed persistence store for the Experience Engine.

Provides transparent, file-based persistence for ExperienceRecord entries.
Performs atomic writes and automatic data sanitization.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

from agent.experience.models import ExperienceRecord

logger = logging.getLogger("PCA.ExperienceStore")

DEFAULT_EXPERIENCES_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "experiences.json"


class ExperienceStore:
    """
    Manages loading and saving ExperienceRecord entries to a local JSON file.
    """

    def __init__(self, storage_path: Optional[Path] = None):
        self.storage_path = storage_path or DEFAULT_EXPERIENCES_PATH
        self._cache: Dict[str, ExperienceRecord] = {}
        self._ensure_storage_dir()
        self.reload()

    def _ensure_storage_dir(self) -> None:
        """Ensures that the directory containing the JSON store exists."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def reload(self) -> None:
        """Reloads all experience records from disk into memory."""
        self._cache.clear()
        if not self.storage_path.exists():
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                if isinstance(raw_data, list):
                    for item_dict in raw_data:
                        try:
                            item = ExperienceRecord.model_validate(item_dict)
                            self._cache[item.id] = item
                        except Exception as e:
                            logger.error("Failed to parse ExperienceRecord from JSON: %s", e)
                elif isinstance(raw_data, dict):
                    for item_id, item_dict in raw_data.items():
                        try:
                            item = ExperienceRecord.model_validate(item_dict)
                            self._cache[item.id] = item
                        except Exception as e:
                            logger.error("Failed to parse ExperienceRecord %s: %s", item_id, e)
            logger.debug("Loaded %d experience records from %s", len(self._cache), self.storage_path)
        except Exception as e:
            logger.error("Error reading experience store from %s: %s", self.storage_path, e)

    def save_all(self) -> None:
        """Flushes the current in-memory cache to the JSON file atomically."""
        self._ensure_storage_dir()
        temp_path = self.storage_path.with_suffix(".tmp")
        try:
            serialized = [item.to_dict() for item in self._cache.values()]
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(serialized, f, indent=2, ensure_ascii=False)
            # Atomic replacement with retry for transient Windows/OneDrive file locks
            replaced = False
            for attempt in range(5):
                try:
                    os.replace(temp_path, self.storage_path)
                    replaced = True
                    break
                except (PermissionError, FileNotFoundError, OSError):
                    time.sleep(0.05)
            if not replaced:
                with open(self.storage_path, "w", encoding="utf-8") as f:
                    json.dump(serialized, f, indent=2, ensure_ascii=False)
                if temp_path.exists():
                    try:
                        temp_path.unlink()
                    except Exception:
                        pass
            logger.debug("Saved %d experience records to %s", len(self._cache), self.storage_path)
        except Exception as e:
            logger.error("Failed to save experience store to %s: %s", self.storage_path, e)
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except Exception:
                    pass
            raise

    def get(self, exp_id: str) -> Optional[ExperienceRecord]:
        """Retrieve a single ExperienceRecord by ID."""
        return self._cache.get(exp_id)

    def save(self, record: ExperienceRecord) -> None:
        """Sanitize, save or update a single ExperienceRecord and persist to disk."""
        record.sanitize()
        record.touch()
        self._cache[record.id] = record
        self.save_all()

    def delete(self, exp_id: str) -> bool:
        """Delete an experience record by ID and persist to disk."""
        if exp_id in self._cache:
            del self._cache[exp_id]
            self.save_all()
            return True
        return False

    def list_all(self) -> List[ExperienceRecord]:
        """Return a list of all experience records in the store."""
        return list(self._cache.values())

    def clear(self) -> None:
        """Removes all items from cache and deletes the storage file if it exists."""
        self._cache.clear()
        if self.storage_path.exists():
            try:
                self.storage_path.unlink()
            except Exception as e:
                logger.warning("Could not delete store file %s: %s", self.storage_path, e)
