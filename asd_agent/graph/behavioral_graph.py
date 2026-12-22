"""
Stage 9: Empirical Learned Behavioral Graph for ASD-Agent
Maintains the verified causal model G_t = (V, E_t) derived exclusively from empirical browser evidence.
Rejects unverified hypotheses and preserves complete evidence provenance and conflict history.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Dict, List, Set, Any, Optional, Tuple

from asd_agent.state.models import Action, FormObservation, StateDelta, TaxonomyEffect
from asd_agent.graph.models import EmpiricalEvidence, EmpiricalEdge, EdgeStatus
from asd_agent.telemetry.run_logger import RunLogger


class BehavioralGraph:
    """Empirically learned behavioral transition graph."""

    def __init__(
        self,
        form_id: str = "UNKNOWN_FORM",
        graph_version: str = "0.1",
        confirmation_threshold: int = 1,
    ):
        self.form_id = form_id
        self.graph_version = graph_version
        self.confirmation_threshold = confirmation_threshold
        self.edges: Dict[str, EmpiricalEdge] = {}
        self.vertices: Set[str] = set()

    @staticmethod
    def extract_context_snapshot(
        before_obs: FormObservation, action_target: str
    ) -> Tuple[Dict[str, str], str]:
        """
        Extracts active field values (excluding the action target) to form context fingerprint.
        Allows context-sensitive transitions: action a under context C -> effect E.
        """
        ctx: Dict[str, str] = {}
        for fid, f in sorted(before_obs.fields.items()):
            if fid != action_target and f.visible and f.value:
                ctx[fid] = f.value

        if not ctx:
            return {}, "GLOBAL"

        raw = json.dumps(ctx, sort_keys=True)
        fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
        return ctx, fingerprint

    def add_empirical_evidence(
        self,
        action: Action,
        delta: StateDelta,
        effect: TaxonomyEffect,
        target: str,
        before_obs: FormObservation,
        after_obs: FormObservation,
        step: int = 0,
        run_id: str = "",
        evidence_level: int = 1,
    ) -> EmpiricalEdge:
        """
        Ingests a verified state-effect observation from browser execution.
        Strict invariant: evidence_level must be >= 1.
        """
        if evidence_level < 1:
            raise ValueError(
                f"Invariant violation: Cannot add empirical evidence with evidence_level={evidence_level}. "
                f"Hypotheses (evidence_level=0) are strictly forbidden from empirical graph!"
            )

        context_snapshot, context_fp = self.extract_context_snapshot(before_obs, action.target)
        before_hash = RunLogger.hash_observation(before_obs)
        after_hash = RunLogger.hash_observation(after_obs)

        # Build immutable evidence record
        evidence_raw = f"{run_id}:{step}:{action.target}:{action.value}:{effect.value}:{target}:{before_hash}:{after_hash}"
        evidence_id = hashlib.sha256(evidence_raw.encode("utf-8")).hexdigest()[:16]

        evidence = EmpiricalEvidence(
            evidence_id=evidence_id,
            run_id=run_id,
            step=step,
            action=action,
            before_observation_hash=before_hash,
            after_observation_hash=after_hash,
            delta_summary={
                "revealed": delta.revealed_fields,
                "hidden": delta.hidden_fields,
                "required_added": delta.required_added,
                "required_removed": delta.required_removed,
                "options_mutated": [str(m[0]) for m in delta.options_mutated],
            },
            effect=effect,
            target=target,
            context_snapshot=context_snapshot,
            evidence_level=evidence_level,
            evidence_source="deterministic_browser_delta",
            timestamp=time.time(),
        )

        edge_id = EmpiricalEdge.compute_edge_id(
            source=action.target,
            condition_op="EQUALS",
            condition_val=action.value,
            action_op=action.op,
            effect=effect,
            target=target,
            context_fingerprint=context_fp,
        )

        if edge_id in self.edges:
            # Existing edge: merge repeated evidence without overwriting history
            edge = self.edges[edge_id]
            edge.evidence_history.append(evidence)
            edge.observation_count += 1
            edge.last_observed_step = step

            if (
                edge.observation_count >= self.confirmation_threshold
                and edge.status != EdgeStatus.CONFLICTED
            ):
                edge.status = EdgeStatus.CONFIRMED
        else:
            # New edge
            status = (
                EdgeStatus.CONFIRMED
                if self.confirmation_threshold <= 1
                else EdgeStatus.OBSERVED
            )
            edge = EmpiricalEdge(
                edge_id=edge_id,
                source=action.target,
                condition_operator="EQUALS",
                condition_value=action.value,
                action_op=action.op,
                effect=effect,
                target=target,
                context_fingerprint=context_fp,
                context_snapshot=context_snapshot,
                status=status,
                observation_count=1,
                first_observed_step=step,
                last_observed_step=step,
                evidence_history=[evidence],
            )
            self.edges[edge_id] = edge
            self.vertices.add(action.target)
            self.vertices.add(target)

        return edge

    def record_null_or_conflicting_transition(
        self,
        action: Action,
        expected_effect: TaxonomyEffect,
        target: str,
        before_obs: FormObservation,
        after_obs: FormObservation,
        step: int = 0,
        run_id: str = "",
    ):
        """
        Records a contradictory transition when an action under known context fails
        to produce the expected effect. Transitions edge to CONFLICTED status.
        """
        context_snapshot, context_fp = self.extract_context_snapshot(before_obs, action.target)
        edge_id = EmpiricalEdge.compute_edge_id(
            source=action.target,
            condition_op="EQUALS",
            condition_val=action.value,
            action_op=action.op,
            effect=expected_effect,
            target=target,
            context_fingerprint=context_fp,
        )

        if edge_id in self.edges:
            edge = self.edges[edge_id]
            edge.status = EdgeStatus.CONFLICTED
            # Append contradiction record to history
            null_evidence = EmpiricalEvidence(
                evidence_id=f"conflict_{step}_{int(time.time())}",
                run_id=run_id,
                step=step,
                action=action,
                before_observation_hash=RunLogger.hash_observation(before_obs),
                after_observation_hash=RunLogger.hash_observation(after_obs),
                delta_summary={"contradiction": f"Expected {expected_effect.value} on {target} not observed"},
                effect=expected_effect,
                target=target,
                context_snapshot=context_snapshot,
                evidence_level=1,
                evidence_source="deterministic_contradiction_check",
                timestamp=time.time(),
            )
            edge.evidence_history.append(null_evidence)

    # --- Query API ---

    def get_edges_for_action(self, action: Action) -> List[EmpiricalEdge]:
        """Returns all edges triggered by the given source action and condition."""
        return [
            e for e in self.edges.values()
            if e.source == action.target and e.condition_value == action.value
        ]

    def get_effects_for_target(self, target: str) -> List[EmpiricalEdge]:
        """Returns all edges that affect the target element."""
        return [e for e in self.edges.values() if e.target == target]

    def get_confirmed_edges(self) -> List[EmpiricalEdge]:
        """Returns only edges confirmed by empirical evidence threshold."""
        return [e for e in self.edges.values() if e.status == EdgeStatus.CONFIRMED]

    def get_conflicted_edges(self) -> List[EmpiricalEdge]:
        """Returns edges with contradictory observations."""
        return [e for e in self.edges.values() if e.status == EdgeStatus.CONFLICTED]

    def get_provenance(self, edge_id: str) -> List[EmpiricalEvidence]:
        """Returns complete audit history of empirical evidence for the edge."""
        edge = self.edges.get(edge_id)
        return edge.evidence_history if edge else []

    # --- Serialization API ---

    def to_dict(self) -> Dict[str, Any]:
        """Produces a deterministically sorted dictionary representation."""
        return {
            "graph_version": self.graph_version,
            "form_id": self.form_id,
            "confirmation_threshold": self.confirmation_threshold,
            "vertices": sorted(list(self.vertices)),
            "edges": [
                self.edges[eid].model_dump()
                for eid in sorted(self.edges.keys())
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        """Serializes the graph to deterministic JSON string."""
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True)

    def save_json(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BehavioralGraph":
        graph = cls(
            form_id=data.get("form_id", "UNKNOWN"),
            graph_version=data.get("graph_version", "0.1"),
            confirmation_threshold=data.get("confirmation_threshold", 1),
        )
        for e_data in data.get("edges", []):
            edge = EmpiricalEdge(**e_data)
            graph.edges[edge.edge_id] = edge
            graph.vertices.add(edge.source)
            graph.vertices.add(edge.target)
        return graph

    @classmethod
    def from_json(cls, json_str: str) -> "BehavioralGraph":
        return cls.from_dict(json.loads(json_str))
