# FormPilot Live URL Autofill

## Overview

FormPilot Phase 13A establishes natural-language task execution on dynamic web forms. Instead of selecting predefined benchmark scenarios, the user provides two inputs:
1. Target Web Page URL
2. Natural-Language Task Instruction

FormPilot inspects the target webpage, extracts a normalized representation of all interactive controls, interprets user intent using Amazon Bedrock (with a local deterministic fallback), maps extracted entities to form fields, activates Autonomous State-Discovery (ASD) when unsatisfied goals are hidden behind dynamic workflow dependencies, executes topological filling, validates state, and seeks user confirmation before submitting.

---

## Architectural Lifecycle

```
User Task + URL
      |
      v
URL Safety Validator (Scheme, Host, Protocol, SSRF checks)
      |
      v
Page & Form Inspector (DOM Extraction -> Normalized PageFormSchema)
      |
      v
Task Interpreter (Bedrock Claude 3 / Deterministic Semantic Parser)
      |
      v
Deterministic Field Mapper (Candidate scoring, type validation, ambiguity detection)
      |
      v
Dependency Analysis
   |-- All required fields visible: Direct Autofill (ASD remains dormant)
   `-- Unsatisfied required field hidden: ASD Discovery Engine Activated
            |
            v
      Hypothesis Generation -> Safe Probing -> State Delta Measurement
            |
            v
      State Effect Confirmation -> Behavioral Graph Update -> Replanning
            |
            v
Topological Autofill & Post-Fill Value Verification
      |
      v
Deterministic Form Validation (0 errors, required check, readiness)
      |
      v
Submission Safety Gate (Review and explicit user confirmation in Product Mode)
      |
      v
Completed Application & Discovered Dependencies Summary
```

---

## Key Capabilities

### 1. Dynamic Form Inspection
Inspects visible and hidden form elements without prior schema knowledge. Resolves associated label text via:
- `<label for="...">`
- Ancestor wrapping `<label>`
- `aria-label` and `aria-labelledby`
- Preceding sibling labels
- Input placeholders and name/id attributes

### 2. Multi-Phrasing Natural Task Understanding
Normalizes varied natural language task instructions into structured intent objects:
```json
{
  "objective": "complete scholarship application",
  "field_values": {
    "applicant_name": "Dr. Robert Chen",
    "institution": "Stanford",
    "lab_grant_code": "LAB-992"
  },
  "constraints": [],
  "unknowns": []
}
```
Tested across 10 distinct task phrasing variations without hardcoded sentence matching.

### 3. Dormant vs Active ASD Activation
- **Dormant Mode**: If all required form fields are visible and match task entities, FormPilot completes the form directly without generating exploratory probes.
- **Active Discovery Mode**: If a required entity (e.g. `lab_grant_code`) is not present in the visible DOM, FormPilot activates safe probing to discover which parent control reveals it.

### 4. Submission Safety Confirmation Gate
To prevent unintended transactions on live forms, FormPilot halts at `READY TO SUBMIT` in normal Product Mode. It displays a summary card detailing completed fields and discovered dependencies, requiring an explicit human click on `[ Confirm & Submit ]`. In Demo Mode, automatic submission can be toggled on.
