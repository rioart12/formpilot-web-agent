"""
Phase 11: Benchmark Evaluator for ASD-Agent Pilot Evaluation
Computes standardized metrics against ground truth:
- Task Success Rate (TSR)
- Causal Dependency Discovery (Precision, Recall, F1)
- Invalid Action Rate (IAR)
- Backtracking Count
- Probe Cost (PC)
- Completion Steps
- Pre-Failure Discovery Rate (PFDR)
- Error Taxonomy Classification (E1-E11)

CRITICAL INVARIANT:
This module is ONLY executed post-hoc by the evaluation harness.
Agents never import or call this evaluator during trial execution.
"""

import json
from pathlib import Path
from typing import Dict, List, Any, Optional, Set, Tuple
from pydantic import BaseModel, Field


class DependencyGroundTruth(BaseModel):
    source: str
    condition_value: str = ""
    effect: str
    target: str


class FormGroundTruth(BaseModel):
    form_id: str
    category: str
    file_name: str
    title: str
    task_instruction: str
    user_profile: Dict[str, Any]
    dependencies: List[DependencyGroundTruth] = Field(default_factory=list)


class TrialEvaluationMetrics(BaseModel):
    run_id: str
    agent_id: str
    form_id: str
    category: str
    random_seed: int
    task_success: bool
    dependency_precision: float
    dependency_recall: float
    dependency_f1: float
    true_positives: int
    false_positives: int
    false_negatives: int
    invalid_action_rate: float
    invalid_action_count: int
    total_actions_attempted: int
    backtracking_count: int
    probe_cost: int
    completion_steps: int
    pre_failure_discovery_rate: float
    error_code: Optional[str] = None
    error_description: Optional[str] = None
    ground_truth_accessed: bool = False


class BenchmarkEvaluator:
    """Post-hoc evaluation engine for Phase 11 Pilot Evaluation."""

    def __init__(self, ground_truth_dir: Optional[Path] = None):
        if ground_truth_dir is None:
            ground_truth_dir = Path(__file__).resolve().parent.parent.parent / "dynamic_form_bench" / "ground_truth"
        self.ground_truth_dir = ground_truth_dir
        self._cache: Dict[str, FormGroundTruth] = {}

    def load_ground_truth(self, form_id: str) -> FormGroundTruth:
        if form_id in self._cache:
            return self._cache[form_id]

        file_path = self.ground_truth_dir / f"{form_id}.json"
        if not file_path.exists():
            raise FileNotFoundError(f"Ground truth not found for form {form_id} at {file_path}")

        data = json.loads(file_path.read_text(encoding="utf-8"))
        gt = FormGroundTruth(**data)
        self._cache[form_id] = gt
        return gt

    def evaluate_dependencies(
        self,
        discovered_edges: List[Dict[str, Any]],
        ground_truth: FormGroundTruth,
    ) -> Tuple[float, float, float, int, int, int]:
        """
        Computes precision, recall, and F1 between discovered causal edges and ground truth.
        Edge identity is based on (source, effect, target). If condition_value is present,
        it is matched case-insensitively.
        """
        gt_deps = ground_truth.dependencies

        # If static form with 0 ground-truth dependencies
        if not gt_deps:
            if not discovered_edges:
                return 1.0, 1.0, 1.0, 0, 0, 0
            else:
                # Discovered nonexistent dependencies -> precision = 0, recall = 1
                return 0.0, 1.0, 0.0, 0, len(discovered_edges), 0

        # Build normalized ground-truth set
        gt_set = set()
        for d in gt_deps:
            norm_cond = d.condition_value.strip().lower() if d.condition_value else ""
            gt_set.add((d.source.strip().lower(), norm_cond, d.effect.strip().upper(), d.target.strip().lower()))

        # Build normalized discovered set
        disc_set = set()
        for e in discovered_edges:
            src = str(e.get("source", "")).strip().lower()
            cond = str(e.get("condition_value", "")).strip().lower()
            eff = str(e.get("effect", "")).strip().upper()
            tgt = str(e.get("target", "")).strip().lower()
            disc_set.add((src, cond, eff, tgt))

        # Match edges: exact match or relaxed condition match
        tp = 0
        matched_gt = set()
        for disc in disc_set:
            matched = False
            for gt in gt_set:
                if gt in matched_gt:
                    continue
                # Match (source, effect, target)
                if disc[0] == gt[0] and disc[2] == gt[2] and disc[3] == gt[3]:
                    # Condition match: either empty in one or matches
                    if not disc[1] or not gt[1] or disc[1] == gt[1]:
                        matched = True
                        matched_gt.add(gt)
                        break
            if matched:
                tp += 1

        fp = len(disc_set) - tp
        fn = len(gt_set) - len(matched_gt)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

        return precision, recall, f1, tp, fp, fn

    def classify_error(
        self,
        task_success: bool,
        history: List[Dict[str, Any]],
        invalid_actions: List[Dict[str, Any]],
        gt: FormGroundTruth,
        discovered_edges: List[Dict[str, Any]],
        max_steps_reached: bool,
        probe_budget_exhausted: bool,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Classifies the run outcome into the formal taxonomy E1-E11."""
        if task_success:
            return None, None

        # Check E6: Action timeout / stabilization timeout
        for step in history:
            if "timeout" in str(step.get("error", "")).lower():
                return "E6", "Browser action or stabilization timeout occurred."

        # Check E3: Destructive trap
        for step in history:
            act = step.get("action", {})
            if "reset" in str(act.get("target", "")).lower() or "clear" in str(act.get("target", "")).lower():
                return "E3", "Destructive reset or clear action triggered."

        # Check E4: Infinite Loop / Cycle (> 3 identical actions consecutively without change)
        if len(history) >= 4:
            recent_acts = [
                (s.get("action", {}).get("op"), s.get("action", {}).get("target"), s.get("action", {}).get("value"))
                for s in history[-4:]
            ]
            if len(set(recent_acts)) == 1:
                return "E4", "Infinite loop detected: repeated identical action with no state change."

        # Check E7: Probe budget exhausted
        if probe_budget_exhausted and not task_success:
            return "E7", "Probe budget exhausted before plan completion."

        # Check E10: Stale observation reference / invalid action on hidden element
        for inv in invalid_actions:
            reason = str(inv.get("reason", "")).lower()
            if "hidden" in reason or "not visible" in reason or "not found" in reason:
                # If hidden dependency wasn't discovered, this is E2
                precision, recall, _, _, _, _ = self.evaluate_dependencies(discovered_edges, gt)
                if recall < 1.0 and len(gt.dependencies) > 0:
                    return "E2", "Hidden dependency miss: attempted interaction on hidden/unrevealed element."
                return "E10", "Stale observation reference: attempted interaction on invalid element."

        # Check E5: Constraint violation submission
        for step in history:
            act = step.get("action", {})
            if act.get("op") == "submit" or "submit" in str(act.get("target", "")).lower():
                # Submit was attempted but form was not completed
                return "E5", "Submitted form with invalid fields or unsatisfied constraints."

        # Check E1: Cascading form invalidation
        # (Overwriting an upstream field that invalidated subsequent fields)
        target_counts: Dict[str, int] = {}
        for step in history:
            act = step.get("action", {})
            tgt = act.get("target")
            if tgt:
                target_counts[tgt] = target_counts.get(tgt, 0) + 1
        if any(cnt > 2 for cnt in target_counts.values()) and max_steps_reached:
            return "E1", "Cascading form invalidation caused repeated field overwrites."

        if max_steps_reached:
            return "E11", "Max step limit reached without completing task."

        return "E11", "Task failed due to unclassified execution impediment."

    def compute_metrics(
        self,
        run_id: str,
        agent_id: str,
        form_id: str,
        random_seed: int,
        task_success: bool,
        history: List[Dict[str, Any]],
        invalid_actions: List[Dict[str, Any]],
        discovered_edges: List[Dict[str, Any]],
        ground_truth_accessed: bool = False,
    ) -> TrialEvaluationMetrics:
        """Computes all primary and diagnostic metrics for a completed trial."""
        gt = self.load_ground_truth(form_id)

        prec, rec, f1, tp, fp, fn = self.evaluate_dependencies(discovered_edges, gt)

        # Filter actual executed action steps
        action_steps = [s for s in history if "action" in s and s.get("event") != "probe_selection"]
        completion_steps = len(action_steps)
        total_actions = completion_steps + len(invalid_actions)
        iar = len(invalid_actions) / max(1, total_actions)

        # Probe Cost: actions with action_type in ("exploration", "restoration")
        probe_cost = 0
        for step in action_steps:
            act = step.get("action", {})
            act_type = step.get("action_type") or act.get("action_type")
            if act_type in ("exploration", "restoration") or act.get("is_exploration"):
                probe_cost += 1

        # Backtracking: count times a previously filled field was modified or cleared
        filled_fields: Dict[str, str] = {}
        backtracking_count = 0
        for step in action_steps:
            act = step.get("action", {})
            act_type = step.get("action_type") or act.get("action_type")
            tgt = act.get("target", "")
            op = act.get("op", "")
            val = str(act.get("value", ""))
            if op in ("fill", "select", "toggle"):
                if tgt in filled_fields and filled_fields[tgt] != val and act_type != "restoration":
                    backtracking_count += 1
                filled_fields[tgt] = val

        # Pre-Failure Discovery Rate (PFDR)
        # Fraction of hidden dependencies discovered before the first invalid action or failure point
        if not gt.dependencies:
            pfdr = 1.0
        else:
            first_fail_step = 999999
            if invalid_actions:
                first_fail_step = invalid_actions[0].get("step", 999999)

            pre_fail_disc = 0
            for e in discovered_edges:
                first_obs = e.get("first_observed_step", 0)
                if first_obs < first_fail_step:
                    # Check if matches any GT
                    for d in gt.dependencies:
                        if e.get("source") == d.source and e.get("target") == d.target and e.get("effect") == d.effect:
                            pre_fail_disc += 1
                            break
            pfdr = pre_fail_disc / max(1, len(gt.dependencies))

        # Error Classification
        max_steps = 40
        max_steps_reached = completion_steps >= max_steps
        probe_exhausted = probe_cost >= 12
        err_code, err_desc = self.classify_error(
            task_success=task_success,
            history=history,
            invalid_actions=invalid_actions,
            gt=gt,
            discovered_edges=discovered_edges,
            max_steps_reached=max_steps_reached,
            probe_budget_exhausted=probe_exhausted,
        )

        return TrialEvaluationMetrics(
            run_id=run_id,
            agent_id=agent_id,
            form_id=form_id,
            category=gt.category,
            random_seed=random_seed,
            task_success=task_success,
            dependency_precision=prec,
            dependency_recall=rec,
            dependency_f1=f1,
            true_positives=tp,
            false_positives=fp,
            false_negatives=fn,
            invalid_action_rate=iar,
            invalid_action_count=len(invalid_actions),
            total_actions_attempted=total_actions,
            backtracking_count=backtracking_count,
            probe_cost=probe_cost,
            completion_steps=completion_steps,
            pre_failure_discovery_rate=pfdr,
            error_code=err_code,
            error_description=err_desc,
            ground_truth_accessed=ground_truth_accessed,
        )
