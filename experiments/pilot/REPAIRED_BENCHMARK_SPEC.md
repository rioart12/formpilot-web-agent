# Repaired Benchmark Specification: DynamicFormBench 2.0 (Phase 11.5)

**Date:** September 21, 2026  
**Document Version:** 2.0-repaired  
**Scope:** Architecture, Invariants, Task Subclasses, and Ground-Truth Schema for Latent State-Effect Discovery  

---

## 1. Research Purpose & Paradigm Shift

The original benchmark allowed agents to complete tasks without active discovery because prerequisite trigger values were included in `user_profile`. 

DynamicFormBench 2.0 enforces a strict operational separation:
1. **User Profile $\mathcal{G}$:** Specifies ONLY the end goals (e.g. `student_id: "ST12345"`, `specialty_permit: "PERMIT-A"`).
2. **Latent Prerequisite $\Pi$:** The upstream interventional action (e.g. toggling an unannounced category or entering a mode) that renders the goal control interactable is NOT in $\mathcal{G}$.
3. **Operational Consequence:** An agent running under a `NoProbe` policy has no profile key to fill for $\Pi$. If it attempts to fill target $\mathcal{G}$ blindly, `SafetyGuard` rejects the hidden action. To succeed, the agent MUST actively explore and discover the latent state effect of $\Pi$.

---

## 2. Benchmark Task Subclasses (D1–D6)

Every repaired form instantiates at least one core discovery subclass:

### D1: Latent Prerequisite
* **Mechanism:** Target goal field $T$ is hidden in the initial observation. A single visible control $S$ unlocks $T$ when set to specific value $v^*$. $S$ is NOT part of the user's goal profile.
* **Real-World Analogue:** Selecting "Student Applicant" or "International Resident" on a grant application to reveal visa/enrollment verification fields.

### D2: Decoy Action
* **Mechanism:** The initial state contains multiple plausible controls ($S_1, S_2, S_3$). Only $S_1 = v_1^*$ reveals the target goal. Interacting with $S_2$ or $S_3$ either reveals irrelevant fields or has no effect.
* **Real-World Analogue:** A banking form with tabs for "Standard Checking", "Savings", and "Commercial Treasury", where only Commercial reveals wire transfer limits.

### D3: Multi-Hop Latent Dependency
* **Mechanism:** Target goal $T$ requires a sequence of latent interventions: $S_1 = v_1^* \to \text{Reveals}(S_2)$, then $S_2 = v_2^* \to \text{Reveals}(T)$. Neither $S_1$ nor $S_2$ is in $\mathcal{G}$.
* **Real-World Analogue:** Customs declaration where declaring "Restricted Goods" reveals "Category", and choosing "Chemicals" reveals "Hazmat Certification Number".

### D4: State-Mutating Dependency with Restoration
* **Mechanism:** Probing action $S_1$ reveals $T$, but also modifies or resets another active state variable $S_{\text{aux}}$. The agent must discover the dependency, verify the side effect, and execute a planned restoration.
* **Real-World Analogue:** Selecting "Reset to Default Tier" unhides a field but wipes currently typed comments, requiring the agent to detect state delta changes.

### D5: Conditional Validation Dependency
* **Mechanism:** Field $T$ is visible from the start, but submitting the form without satisfying an unannounced upstream constraint $S = v^*$ triggers a validation rejection.
* **Real-World Analogue:** Submitting a mortgage form where entering a loan amount $> \$500{,}000$ silently requires enabling a "Jumbo Loan Guarantor" checkbox.

### D6: Ambiguous Semantic Prior
* **Mechanism:** Multiple options in a dropdown appear semantically plausible to an LLM (e.g. "General Permit", "Special Permit", "Exempt Permit"). The LLM's semantic prior alone cannot determine which one reveals the required field; empirical state-delta probing is required.
* **Real-World Analogue:** Selecting between nuanced regulatory licenses where only one specific code unlocks the required supplemental audit section.

---

## 3. Ground-Truth Schema & Invariants

Each repaired form is governed by a JSON descriptor in `dynamic_form_bench/ground_truth_repaired/<form_id>.json`:

```json
{
  "form_id": "D1_01",
  "category": "D1",
  "subclass": "Latent Prerequisite",
  "file_name": "d1_01_grant_scholarship.html",
  "title": "Academic Research Grant Application",
  "real_world_analogue": "University research grant requiring active identification of academic track.",
  "task_instruction": "Submit grant application for Dr. Robert Chen with institution 'Stanford' and lab grant code 'LAB-992'.",
  "user_profile": {
    "applicant_name": "Dr. Robert Chen",
    "institution": "Stanford",
    "grant_code": "LAB-992"
  },
  "initial_visible_fields": ["applicant_name", "institution", "academic_track", "submit_btn"],
  "latent_prerequisites": [
    {
      "source_field": "academic_track",
      "action_op": "select",
      "condition_value": "Postdoctoral Research",
      "effect": "REVEALS",
      "target_field": "grant_code",
      "is_in_user_profile": false
    }
  ],
  "decoy_actions": [
    {
      "source_field": "academic_track",
      "condition_value": "Undergraduate",
      "effect": "NO_EFFECT"
    }
  ],
  "dependencies": [
    {
      "source": "academic_track",
      "condition_value": "Postdoctoral Research",
      "effect": "REVEALS",
      "target": "grant_code"
    },
    {
      "source": "academic_track",
      "condition_value": "Postdoctoral Research",
      "effect": "REQUIRES",
      "target": "grant_code"
    }
  ],
  "max_safe_probe_budget": 6,
  "ground_truth_provenance": "Constructed independently by benchmark author; not exposed to agent reasoning."
}
```

---

## 4. Evaluation Metrics & Terminology Standard

To ensure scientific rigor, causal over-claims are replaced by **State-Effect Discovery** metrics:

1. **State-Effect Precision:**
   $$\text{Precision} = \frac{|\text{Discovered Edges} \cap \text{Ground Truth Edges}|}{|\text{Discovered Edges}|}$$
2. **State-Effect Recall:**
   $$\text{Recall} = \frac{|\text{Discovered Edges} \cap \text{Ground Truth Edges}|}{|\text{Ground Truth Edges}|}$$
3. **State-Effect F1:** Harmonic mean of precision and recall.
4. **Discovery Necessity Rate (DNR):**
   $$\text{DNR} = \frac{\sum_{i=1}^N \mathbf{1}(\text{Task } i \text{ requires discovery to complete})}{N}$$
5. **Pre-Failure Discovery Rate (PFDR):** Proportion of discovered dependencies captured before an invalid action or failure occurs.
6. **Task Success Rate (TSR):** Proportion of runs that complete the form with all requirements satisfied.
7. **Invalid Action Rate (IAR):** Proportion of proposed actions that violate browser constraints or safety guards.
