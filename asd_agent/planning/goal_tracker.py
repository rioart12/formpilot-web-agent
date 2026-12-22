"""
Stage 10: Dynamic Goal Tracker for ASD-Agent
Tracks fulfillment status of user target goals against dynamic form observations.
Classifies goals as SATISFIED, AVAILABLE, BLOCKED, INVALIDATED, or UNRESOLVED.
Detects state-mutation and validation-induced goal invalidations.
"""

from enum import Enum
from typing import Dict, Any, List, Optional, Set
from pydantic import BaseModel, Field

from asd_agent.state.models import FormObservation, FormFieldState


class GoalStatus(str, Enum):
    SATISFIED = "SATISFIED"        # Field is visible, enabled, and matches target value without validation errors
    AVAILABLE = "AVAILABLE"        # Field is visible and enabled, but value not yet matched
    BLOCKED = "BLOCKED"            # Field is present but hidden or disabled, or blocked by pending constraint
    INVALIDATED = "INVALIDATED"    # Field was previously satisfied but invalidated by mutation or validation failure
    UNRESOLVED = "UNRESOLVED"      # Field is not yet present in DOM/observation


class GoalItem(BaseModel):
    """Represents the tracking state of an individual goal field."""
    field_id: str
    target_value: Any
    status: GoalStatus = GoalStatus.UNRESOLVED
    last_observed_value: Optional[str] = None
    invalidation_reason: Optional[str] = None


class GoalTracker:
    """Tracks status of profile-derived goals across dynamic form states."""

    def __init__(self, user_profile: Dict[str, Any]):
        self.user_profile = user_profile
        self.goals: Dict[str, GoalItem] = {}
        self.previously_satisfied: Set[str] = set()

        for fid, target_val in user_profile.items():
            self.goals[fid] = GoalItem(
                field_id=fid,
                target_value=target_val,
                status=GoalStatus.UNRESOLVED,
            )

    @staticmethod
    def _values_match(observed_val: Any, target_val: Any) -> bool:
        """Determines if the observed field value satisfies the target goal value."""
        if observed_val is None or target_val is None:
            return observed_val == target_val

        obs_str = str(observed_val).strip()
        tgt_str = str(target_val).strip()

        # Direct string equality
        if obs_str == tgt_str:
            return True

        # Case-insensitive equality
        if obs_str.lower() == tgt_str.lower():
            return True

        # Boolean / checkbox normalization
        truthy = {"true", "yes", "1", "on", "checked"}
        falsy = {"false", "no", "0", "off", "unchecked", ""}
        if obs_str.lower() in truthy and tgt_str.lower() in truthy:
            return True
        if obs_str.lower() in falsy and tgt_str.lower() in falsy:
            return True

        # Numeric equivalence
        try:
            return float(obs_str) == float(tgt_str)
        except ValueError:
            pass

        return False

    def update_goals(self, observation: FormObservation) -> Dict[str, GoalItem]:
        """
        Updates each goal's status against the current form observation.
        Detects invalidations of previously satisfied goals when values mutate or validation fails.
        """
        for fid, goal in self.goals.items():
            field: Optional[FormFieldState] = observation.fields.get(fid)

            if field is None:
                if fid in self.previously_satisfied:
                    goal.status = GoalStatus.INVALIDATED
                    goal.invalidation_reason = "Field disappeared from form DOM"
                    self.previously_satisfied.discard(fid)
                else:
                    goal.status = GoalStatus.UNRESOLVED
                continue

            goal.last_observed_value = field.value

            # Hidden or disabled field
            if not field.visible:
                if fid in self.previously_satisfied:
                    goal.status = GoalStatus.INVALIDATED
                    goal.invalidation_reason = "Field became hidden"
                    self.previously_satisfied.discard(fid)
                else:
                    goal.status = GoalStatus.BLOCKED
                continue

            if not field.enabled:
                if fid in self.previously_satisfied:
                    goal.status = GoalStatus.INVALIDATED
                    goal.invalidation_reason = "Field became disabled"
                    self.previously_satisfied.discard(fid)
                else:
                    goal.status = GoalStatus.BLOCKED
                continue

            # Field is visible and enabled
            matches = self._values_match(field.value, goal.target_value)

            # Check for active validation failure on this field
            validation_failed = bool(field.validation_message) or any(
                fid.lower() in alert.lower() for alert in observation.active_alerts
            )

            if matches:
                if validation_failed:
                    goal.status = GoalStatus.INVALIDATED
                    goal.invalidation_reason = field.validation_message or "Field validation failed"
                    self.previously_satisfied.discard(fid)
                else:
                    goal.status = GoalStatus.SATISFIED
                    goal.invalidation_reason = None
                    self.previously_satisfied.add(fid)
            else:
                if fid in self.previously_satisfied:
                    goal.status = GoalStatus.INVALIDATED
                    goal.invalidation_reason = (
                        f"Field value mutated from '{goal.target_value}' to '{field.value}'"
                    )
                    self.previously_satisfied.discard(fid)
                else:
                    goal.status = GoalStatus.AVAILABLE

        return self.goals

    def invalidate_goal(self, field_id: str, reason: str):
        """Explicitly forces invalidation of a goal (e.g. from cross-field validation effect)."""
        if field_id in self.goals:
            self.goals[field_id].status = GoalStatus.INVALIDATED
            self.goals[field_id].invalidation_reason = reason
            self.previously_satisfied.discard(field_id)

    def is_all_satisfied(self) -> bool:
        """Returns True if every target goal has SATISFIED status."""
        return all(g.status == GoalStatus.SATISFIED for g in self.goals.values())

    def get_status(self, field_id: str) -> Optional[GoalStatus]:
        goal = self.goals.get(field_id)
        return goal.status if goal else None

    def get_satisfied_goals(self) -> List[str]:
        return [fid for fid, g in self.goals.items() if g.status == GoalStatus.SATISFIED]

    def get_remaining_goals(self) -> List[str]:
        return [fid for fid, g in self.goals.items() if g.status != GoalStatus.SATISFIED]

    def get_available_goals(self) -> List[str]:
        return [fid for fid, g in self.goals.items() if g.status == GoalStatus.AVAILABLE]

    def get_blocked_goals(self) -> List[str]:
        return [
            fid for fid, g in self.goals.items()
            if g.status in (GoalStatus.BLOCKED, GoalStatus.UNRESOLVED)
        ]

    def get_invalidated_goals(self) -> List[str]:
        return [fid for fid, g in self.goals.items() if g.status == GoalStatus.INVALIDATED]

    def to_dict(self) -> Dict[str, Any]:
        return {fid: g.model_dump() for fid, g in sorted(self.goals.items())}
