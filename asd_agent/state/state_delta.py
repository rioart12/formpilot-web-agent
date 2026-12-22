"""
Deterministic State Delta Engine
Computes semantic state difference between observations: Delta O_t = O_{t+1} - O_t
Filters out cosmetic attributes, layout jitter, and irrelevant styling changes.
"""

from typing import Dict, List, Set, Tuple
from asd_agent.state.models import FormObservation, FormFieldState, StateDelta


class StateDeltaEngine:
    """Computes deterministic semantic diffs between two FormObservations."""

    @staticmethod
    def compute_delta(before: FormObservation, after: FormObservation) -> StateDelta:
        delta = StateDelta()
        
        before_fields = before.fields
        after_fields = after.fields
        all_field_ids = set(before_fields.keys()).union(set(after_fields.keys()))

        for fid in all_field_ids:
            b = before_fields.get(fid)
            a = after_fields.get(fid)

            # 1. Visibility transitions (REVEALS / HIDES)
            b_vis = b.visible if b else False
            a_vis = a.visible if a else False

            if not b_vis and a_vis:
                delta.revealed_fields.append(fid)
            elif b_vis and not a_vis:
                delta.hidden_fields.append(fid)

            # If element is not currently visible in both states, skip attribute diffs
            if not b or not a:
                continue

            # 2. Enablement transitions (ENABLES / DISABLES)
            if not b.enabled and a.enabled:
                delta.enabled_fields.append(fid)
            elif b.enabled and not a.enabled:
                delta.disabled_fields.append(fid)

            # 3. Requirement transitions (REQUIRES / UNREQUIRES)
            if not b.required and a.required:
                delta.required_added.append(fid)
            elif b.required and not a.required:
                delta.required_removed.append(fid)

            # 4. Options set mutations (CHANGES_OPTIONS)
            if b.options != a.options:
                delta.options_mutated.append((fid, b.options, a.options))

            # 5. Validation message mutations (CHANGES_VALIDATION)
            if b.validation_message != a.validation_message:
                delta.validation_mutated.append((fid, b.validation_message, a.validation_message))

        # 6. Active Alerts diff
        before_alerts_set = set(before.active_alerts)
        after_alerts_set = set(after.active_alerts)

        delta.alerts_added = list(after_alerts_set - before_alerts_set)
        delta.alerts_removed = list(before_alerts_set - after_alerts_set)

        return delta
