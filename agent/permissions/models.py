"""
Data models for capability permission governance in Personal Cognitive Agent (PCA).

Separates capability-level governance (permission to use an execution environment)
from action-level safety confirmation (user confirmation for destructive operations).
"""

import time
import uuid
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class PermissionStatus(str, Enum):
    """
    Governance status of a capability permission.

    NOT_REQUESTED - Initial state; permission has not been asked or granted.
    GRANTED       - User or policy has explicitly granted permission.
    DENIED        - User or policy has explicitly denied or revoked permission.
    """
    NOT_REQUESTED = "NOT_REQUESTED"
    GRANTED = "GRANTED"
    DENIED = "DENIED"


class CapabilityPermission(BaseModel):
    """
    Structured record representing permission granted or denied for a capability.
    """
    id: str = Field(default_factory=lambda: f"PERM_{uuid.uuid4().hex[:10]}")
    capability: str
    action: Optional[str] = None
    status: PermissionStatus = PermissionStatus.NOT_REQUESTED
    description: str = ""
    granted_at: Optional[float] = None
    updated_at: float = Field(default_factory=time.time)
    details: Dict[str, Any] = Field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "capability": self.capability,
            "action": self.action,
            "status": self.status.value,
            "description": self.description,
            "granted_at": self.granted_at,
            "updated_at": self.updated_at,
            "details": self.details,
        }
