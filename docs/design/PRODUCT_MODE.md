# FormPilot Product Mode Specification (Phase 12B.2)

## 1. Product Statement

> "An intelligent engineering tool that happens to understand forms."

FormPilot is designed for business operators, developers, and compliance officers who need automated form completion across complex dynamic interfaces without brittle hardcoded scripts or guesswork.

---

## 2. Core User Experience Architecture

Product Mode provides a focused, calm workspace organized into two primary regions:

```text
┌──────────────────────────────────────────────────────────┐
│ FormPilot   Academic Research Grant Application ● RUNNING│
├──────────────────────────────────────────────────────────┤
│ TASK                                                     │
│ Submit grant application for Dr. Robert Chen             │
├───────────────────────────────────┬──────────────────────┤
│                                   │                      │
│ LIVE FORM (60%)                   │ WHAT FORMPILOT       │
│                                   │ LEARNED (40%)        │
│ • Inspected document canvas       │                      │
│ • Blue border on active probe     │ Academic Career Track│
│ • Green highlight on reveal       │         ↓            │
│ • Direct DOM synchronization      │      REVEALS         │
│                                   │         ↓            │
│                                   │ Institutional Lab    │
│                                   │ Grant Code           │
│                                   ├──────────────────────┤
│                                   │ STATE EVIDENCE       │
│                                   │ [View Evidence]      │
│                                   ├──────────────────────┤
│                                   │ AGENT ACTIVITY       │
│                                   │ Concise stream       │
└───────────────────────────────────┴──────────────────────┘
```

---

## 3. Discovered Dependency Filtering Logic

In raw research mode, the Behavioral Graph records all graph mutations, including self-transitions (e.g., `applicant_name -> CHANGES_VALIDATION -> applicant_name`).

In Product Mode, the interface filters out internal noise to highlight only meaningful cross-field causal discoveries:

1. **Self-Edge Suppression**: Edges where `source == target` are excluded from the primary card.
2. **Semantic Relationship Highlighting**: Only edges where `effect` is `REVEALS`, `ENABLES`, or `REQUIRES` are displayed.
3. **Deduplication Priority**: When both `REVEALS` and `REQUIRES` link the same source and target, `REVEALS` is prioritized as the dominant relationship.
4. **Human Label Mapping**: Internal identifiers (e.g. `academic_track`, `grant_code`) are automatically mapped to readable form labels ("Academic Career Track", "Institutional Lab Grant Code").

---

## 4. Progressive Evidence Disclosure

To maintain clarity without sacrificing scientific verifiability, evidence disclosure follows a progressive disclosure pattern:

- **Level 1 (Default)**: The dominant dependency card visually demonstrates what was unlocked (`Trigger ──[REVEALS]──> Revealed Field`).
- **Level 2 (Expanded via `View Evidence`)**: The Epistemic Triad is revealed:
  - **Hypothesis (Amber Dashed)**: LLM suggestion of a potential causal dependency prior to testing.
  - **Observed Delta (Cyan Solid)**: The concrete before/after DOM mutation measured by the browser state delta engine.
  - **Confirmed Effect (Emerald Solid)**: The empirically verified relationship added to the completion plan.

---

## 5. Concise Activity Stream Schema

Instead of exposing microsecond engine events and raw counters, Product Mode presents user-oriented milestones:

| Tag | Level | Purpose | Example Message |
| :--- | :--- | :--- | :--- |
| `INIT` | Status | Session initialization | "FormPilot started execution" |
| `INSPECT`| State | Form goal assessment | "Inspected form: awaiting required field (grant_code)" |
| `HYPO` | Discovery | Epistemic prior formation | "Hypothesis: Setting Academic Career Track may reveal Institutional Lab Grant Code" |
| `PROBE` | Action | Safe empirical probing | "Testing safe interaction on Academic Career Track" |
| `CHANGE` | Delta | Observed DOM appearance | "1 required field appeared: Institutional Lab Grant Code" |
| `VERIFY` | Evidence | Effect confirmation | "Discovered: Academic Career Track unlocks Institutional Lab Grant Code" |
| `REPLAN` | Plan | Topological re-ordering | "Updating completion path with discovered relationship" |
| `FILL` | Execution| Target value insertion | "Filled Institutional Lab Grant Code with provided value" |
| `DONE` | Success | Submission confirmation | "Form submitted successfully" |

---

## 6. Safety & Human Takeover

FormPilot includes a non-intrusive safety control system:
- **Take Control (`Ctrl+T`)**: Hands complete control of the browser canvas to the human operator if unexpected barriers occur.
- **Pause (`Ctrl+P`)**: Freezes agent execution, allowing the user to inspect the form state at any moment.
- **Step (`Space`)**: Advances execution one atomic action at a time for high-stakes audits.
