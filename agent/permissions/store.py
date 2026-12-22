"""
File-backed persistent storage for capability permissions.

Persists governance decisions to local JSON without external database dependencies.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

from agent.permissions.models import CapabilityPermission, PermissionStatus

logger = logging.getLogger("PCA.PermissionStore")

DEFAULT_STORAGE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "permissions.json"


class PermissionStore:
    """Manages serialization and retrieval of CapabilityPermission records."""

    def __init__(self, storage_path: Optional[Path] = None):
        self.storage_path = storage_path or DEFAULT_STORAGE_PATH
        self._cache: Dict[str, CapabilityPermission] = {}
        self._ensure_storage_dir()
        self.reload()

    def _ensure_storage_dir(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def reload(self) -> None:
        """Loads permission records from disk into memory."""
        self._cache.clear()
        if not self.storage_path.exists():
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                if isinstance(raw_data, list):
                    for item_dict in raw_data:
                        try:
                            item = CapabilityPermission.model_validate(item_dict)
                            self._cache[self._key_for(item.capability, item.action)] = item
                        except Exception as e:
                            logger.error("Failed to parse CapabilityPermission from JSON: %s", e)
                elif isinstance(raw_data, dict):
                    for item_dict in raw_data.values():
                        try:
                            item = CapabilityPermission.model_validate(item_dict)
                            self._cache[self._key_for(item.capability, item.action)] = item
                        except Exception as e:
                            logger.error("Failed to parse CapabilityPermission dict: %s", e)
        except Exception as e:
            logger.error("Failed to read permissions file %s: %s", self.storage_path, e)

    def flush(self) -> None:
        """Writes in-memory cache to the JSON file atomically."""
        try:
            temp_path = self.storage_path.with_suffix(".tmp")
            data = [item.model_dump() for item in self._cache.values()]
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            temp_path.replace(self.storage_path)
        except Exception as e:
            logger.error("Failed to write permissions file %s: %s", self.storage_path, e)

    @staticmethod
    def _key_for(capability: str, action: Optional[str] = None) -> str:
        act = action or "*"
        return f"{capability.strip().lower()}:{act.strip().lower()}"

    def get(self, capability: str, action: Optional[str] = None) -> Optional[CapabilityPermission]:
        """Retrieves permission record for a capability and optional action."""
        # 1. Exact match (capability:action)
        key = self._key_for(capability, action)
        if key in self._cache:
            return self._cache[key]
        # 2. Wildcard fallback (capability:*)
        wildcard_key = self._key_for(capability, "*")
        return self._cache.get(wildcard_key)

    def save(self, permission: CapabilityPermission) -> None:
        """Saves or updates a permission record."""
        permission.touch()
        key = self._key_for(permission.capability, permission.action)
        self._cache[key] = permission
        self.flush()

    def delete(self, capability: str, action: Optional[str] = None) -> bool:
        """Removes a permission record."""
        key = self._key_for(capability, action)
        if key in self._cache:
            del self._cache[key]
            self.flush()
            return True
        return False

    def list_all(self) -> List[CapabilityPermission]:
        """Returns all registered permission records."""
        return list(self._cache.values())
