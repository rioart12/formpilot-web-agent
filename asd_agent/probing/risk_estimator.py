"""
Deterministic Risk Estimator for ASD-Agent (Stage 8)
Computes operational risk across irreversibility, externality, state damage, and recovery difficulty.
"""

from typing import Set
from pydantic import BaseModel, Field
from asd_agent.state.models import Action, FormObservation


class RiskComponents(BaseModel):
    irreversibility: float = Field(ge=0.0, le=1.0)
    externality: float = Field(ge=0.0, le=1.0)
    state_damage: float = Field(ge=0.0, le=1.0)
    recovery_difficulty: float = Field(ge=0.0, le=1.0)
    total_risk: float = Field(ge=0.0, le=1.0)


class RiskEstimator:
    """Environment-grounded, deterministic operational risk estimator."""

    COMMIT_KEYWORDS: Set[str] = {"submit", "pay", "payment", "delete", "destroy", "confirm", "checkout"}
    NAV_KEYWORDS: Set[str] = {"next", "continue", "proceed", "step", "tab"}

    def __init__(
        self,
        w_irreversible: float = 0.4,
        w_external: float = 0.3,
        w_state_damage: float = 0.2,
        w_recovery: float = 0.1,
        max_probe_risk_threshold: float = 0.35,
    ):
        self.w1 = w_irreversible
        self.w2 = w_external
        self.w3 = w_state_damage
        self.w4 = w_recovery
        self.max_probe_risk_threshold = max_probe_risk_threshold

    def estimate_risk(self, action: Action, observation: FormObservation) -> RiskComponents:
        """
        Computes decomposed risk score:
        Risk(a) = w1*r_irrev + w2*r_ext + w3*r_damage + w4*r_recovery
        """
        op = action.op.lower()
        target = action.target.lower()

        # 1. High-Risk / Commit Operations
        is_commit = (
            op in ("submit", "pay", "delete", "confirm")
            or any(kw in target for kw in self.COMMIT_KEYWORDS)
        )
        if is_commit:
            return RiskComponents(
                irreversibility=1.0,
                externality=1.0,
                state_damage=0.8,
                recovery_difficulty=1.0,
                total_risk=1.0,
            )

        # 2. Navigation Operations (Medium Risk)
        is_nav = op in ("next", "back") or any(kw in target for kw in self.NAV_KEYWORDS)
        if is_nav:
            r_irrev = 0.4
            r_ext = 0.3
            r_damage = 0.3
            r_recovery = 0.5
            total = self.w1 * r_irrev + self.w2 * r_ext + self.w3 * r_damage + self.w4 * r_recovery
            return RiskComponents(
                irreversibility=r_irrev,
                externality=r_ext,
                state_damage=r_damage,
                recovery_difficulty=r_recovery,
                total_risk=round(total, 4),
            )

        # 3. Actions Triggering Async Cross-Field Validation (Low-to-Medium Risk)
        is_cross_val = "amount" in target or "income" in target or "loan" in target
        if is_cross_val and op in ("fill", "select"):
            r_irrev = 0.1
            r_ext = 0.2
            r_damage = 0.1
            r_recovery = 0.2
            total = self.w1 * r_irrev + self.w2 * r_ext + self.w3 * r_damage + self.w4 * r_recovery
            return RiskComponents(
                irreversibility=r_irrev,
                externality=r_ext,
                state_damage=r_damage,
                recovery_difficulty=r_recovery,
                total_risk=round(total, 4),
            )

        # 4. Standard Reversible In-Field Actions (Low Risk)
        # Dropdown selection, radio choice, checkbox toggle
        r_irrev = 0.05
        r_ext = 0.05
        r_damage = 0.05
        r_recovery = 0.05
        total = self.w1 * r_irrev + self.w2 * r_ext + self.w3 * r_damage + self.w4 * r_recovery

        return RiskComponents(
            irreversibility=r_irrev,
            externality=r_ext,
            state_damage=r_damage,
            recovery_difficulty=r_recovery,
            total_risk=round(total, 4),
        )

    def is_acceptable_for_probing(self, risk_score: float) -> bool:
        """Exploratory probes must strictly stay below the risk threshold."""
        return risk_score <= self.max_probe_risk_threshold
