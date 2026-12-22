"""
Deterministic Candidate Action Generator for ASD-Agent (Stage 8)
Generates legal, non-destructive candidate exploratory actions from current observation and hypotheses.
"""

from typing import List, Dict, Any, Optional, Set
from asd_agent.state.models import Action, FormObservation
from asd_agent.probing.models import HypothesisGenerationResult
from asd_agent.execution.safety_guard import SafetyGuard


class CandidateGenerator:
    """Generates and filters legal exploratory candidate actions."""

    @staticmethod
    def generate_candidates(
        observation: FormObservation,
        user_profile: Dict[str, Any],
        hypotheses: Optional[HypothesisGenerationResult] = None,
    ) -> List[Action]:
        """
        Produces a deterministically ordered list of safe candidate exploratory probes.
        Combines Stage 5 semantic hypothesis suggestions with deterministic UI candidates.
        """
        seen_keys: Set[str] = set()
        candidates: List[Action] = []

        def add_candidate(act: Action):
            key = f"{act.op}:{act.target}:{act.value}"
            if key not in seen_keys:
                # Deterministic environment safety validation
                is_valid, _ = SafetyGuard.validate_action(act, observation, allow_commit=False)
                if is_valid:
                    seen_keys.add(key)
                    candidates.append(act)

        # 1. Ingest Stage 5 hypothesis proposals if target is visible and legal
        if hypotheses and hypotheses.candidate_probes:
            for p in hypotheses.candidate_probes:
                clean_target = p.target_field_id.lstrip("#")
                field = observation.fields.get(clean_target)
                if field and field.visible and field.enabled:
                    add_candidate(
                        Action(
                            op=p.action_op,
                            target=clean_target,
                            value=p.probe_value,
                            action_type="exploration",
                            rationale=f"Hypothesis probe: {p.rationale}",
                        )
                    )

        # 2. Ingest deterministic candidates from visible interactive controls
        for fid, f in sorted(observation.fields.items()):
            if not f.visible or not f.enabled:
                continue

            # Skip submit buttons and commit controls
            if f.tag == "button" or "submit" in fid.lower():
                continue

            # Dropdowns
            if f.tag == "select" and f.options:
                for opt in f.options:
                    if opt != "" and opt != f.value:
                        add_candidate(
                            Action(
                                op="select",
                                target=fid,
                                value=opt,
                                action_type="exploration",
                                rationale=f"Deterministic dropdown option probe: '{opt}'",
                            )
                        )
            # Checkbox / Toggles
            elif f.tag == "input":
                role_lower = f.role.lower()
                if "checkbox" in role_lower or "checkbox" in f.selector or "checkbox" in fid.lower():
                    new_val = "off" if f.value else "on"
                    add_candidate(
                        Action(
                            op="toggle",
                            target=fid,
                            value=new_val,
                            action_type="exploration",
                            rationale="Deterministic checkbox toggle probe",
                        )
                    )
                else:
                    # Text/number inputs: Propose profile value if available, else safe test probe
                    profile_val = user_profile.get(fid)
                    if profile_val is not None:
                        probe_val = str(profile_val)
                    elif "number" in role_lower or any(w in fid.lower() for w in ["amount", "income", "age", "year", "limit"]):
                        probe_val = "1000"
                    else:
                        probe_val = "ProbeValue"
                    if probe_val != f.value:
                        add_candidate(
                            Action(
                                op="fill",
                                target=fid,
                                value=probe_val,
                                action_type="exploration",
                                rationale="Deterministic input fill probe",
                            )
                        )

        # Deterministic sorting: ensures identical ordering across runs
        candidates.sort(key=lambda a: (a.target, a.op, a.value))
        return candidates
