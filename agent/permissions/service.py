"""
PermissionService: Governance service for managing capability permissions.

Ensures sensitive capabilities (like Windows Desktop application execution)
require explicit permission while preserving backwards compatibility for
existing baseline capabilities (browser, filesystem, terminal).
"""

import logging
import time
from typing import Any, Dict, List, Optional

from agent.permissions.models import CapabilityPermission, PermissionStatus
from agent.permissions.store import PermissionStore

logger = logging.getLogger("PCA.PermissionService")


class PermissionService:
    """Provides high-level permission queries, granting, and revoking."""

    def __init__(self, store: Optional[PermissionStore] = None) -> None:
        self.store = store or PermissionStore()

    def get_status(self, capability: str, action: Optional[str] = None) -> PermissionStatus:
        """Returns the current permission status for a capability and action."""
        record = self.store.get(capability, action)
        if record is not None:
            return record.status

        # Default governance policy: desktop_app starts as NOT_REQUESTED
        if capability.lower() == "desktop_app":
            return PermissionStatus.NOT_REQUESTED

        # Baseline capabilities default to GRANTED
        return PermissionStatus.GRANTED

    def is_granted(self, capability: str, action: Optional[str] = None) -> bool:
        """Returns True if capability and action have explicit GRANTED status."""
        return self.get_status(capability, action) == PermissionStatus.GRANTED

    def grant(
        self,
        capability: str,
        action: Optional[str] = None,
        description: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> CapabilityPermission:
        """Grants permission for a capability and optional action."""
        perm = self.store.get(capability, action)
        if perm is None:
            perm = CapabilityPermission(
                capability=capability.lower(),
                action=action.lower() if action else None,
                status=PermissionStatus.GRANTED,
                description=description,
                granted_at=time.time(),
                details=details or {},
            )
        else:
            perm.status = PermissionStatus.GRANTED
            perm.granted_at = time.time()
            if description:
                perm.description = description
            if details:
                perm.details.update(details)

        self.store.save(perm)
        logger.info("Granted permission: %s (action=%s)", capability, action)
        return perm

    def revoke(
        self,
        capability: str,
        action: Optional[str] = None,
        reason: str = "",
    ) -> CapabilityPermission:
        """Revokes permission for a capability and optional action."""
        perm = self.store.get(capability, action)
        if perm is None:
            perm = CapabilityPermission(
                capability=capability.lower(),
                action=action.lower() if action else None,
                status=PermissionStatus.DENIED,
                description=reason,
                granted_at=None,
                details={"revocation_reason": reason} if reason else {},
            )
        else:
            perm.status = PermissionStatus.DENIED
            perm.granted_at = None
            if reason:
                perm.details["revocation_reason"] = reason

        self.store.save(perm)
        logger.info("Revoked permission: %s (action=%s)", capability, action)
        return perm

    def list_permissions(self) -> List[CapabilityPermission]:
        """Lists all permission records, ensuring desktop_app is always listed."""
        records = self.store.list_all()
        has_desktop = any(p.capability.lower() == "desktop_app" for p in records)
        if not has_desktop:
            records.append(
                CapabilityPermission(
                    capability="desktop_app",
                    action=None,
                    status=PermissionStatus.NOT_REQUESTED,
                    description="Windows desktop application execution",
                )
            )
        return records
