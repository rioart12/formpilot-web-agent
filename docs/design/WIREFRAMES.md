# LOW-FIDELITY WIREFRAMES: FORMPILOT (PHASE 12A)

**Product:** FormPilot  
**Phase:** 12A (Design Exploration & UX Research)  
**Status:** Structural Wireframe Specifications  

This document provides precise structural ASCII wireframes for all core MVP operational states.

---

## 1. Screen 1: Task Entry & Profile Launchpad

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ FormPilot                                                                    v1.0.0    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   New Automated Form Task                                                              │
│   Configure target URL and profile data to begin state-discovery automation.          │
│                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ TARGET FORM URL                                                                │   │
│   │ [ https://grants.gov/apply/veteran-scholarship-2026                          ] │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                        │
│   ┌─ USER PROFILE ATTRIBUTES ──────────────────────────────────────────────────────┐   │
│   │ Select profile: [ Jane Doe (Veteran Applicant)                              ▼] │   │
│   │                                                                                │   │
│   │ full_name:        Jane Doe                                                     │   │
│   │ email:            jane.doe@example.org                                         │   │
│   │ citizenship:      US Citizen                                                   │   │
│   │ veteran_status:   US Military Veteran                                          │   │
│   │ veteran_id:       VET-8829-X                                                   │   │
│   │ service_branch:   Army                                                         │   │
│   │                                                                                │   │
│   │ [+ Add Profile Field]                                                          │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                        │
│   ┌─ DISCOVERY & SAFETY CONTROLS ──────────────────────────────────────────────────┐   │
│   │ Probe Budget: [ 8 probes max ]      Restoration: [✔ Mandatory baseline revert] │   │
│   │ Mode:         (●) Autonomous Execution   ( ) Step-by-Step Interactive Approval │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                        │
│   [ Start FormPilot Automation ]        [ Cancel ]                                     │
│                                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Screen 2: Active Execution Workspace (Initial Inspection)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [FormPilot]  grants.gov/apply/veteran-scholarship-2026   Status: [INSPECTING]   [Pause]│
├────────────────────────────────────────┬───────────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (60%)            │ AGENT WORKBENCH (40%)                         │
│                                        │                                               │
│  State Veteran Scholarship             │ ┌─ BEHAVIORAL GRAPH (0 rules) ──────────────┐ │
│                                        │ │ Graph empty. Scanning visible DOM...      │ │
│  Applicant Full Name                   │ └───────────────────────────────────────────┘ │
│  [ Jane Doe                          ] │                                               │
│                                        │ ┌─ UNFULFILLED GOALS (2) ───────────────────┐ │
│  Citizenship Status                    │ │ ! veteran_id (absent from initial DOM)    │ │
│  [ Select Citizenship              ▼ ] │ │ ! service_branch (absent from initial DOM)│ │
│                                        │ └───────────────────────────────────────────┘ │
│  State / Province                      │                                               │
│  [ Select State                    ▼ ] │ ┌─ ACTIVE HYPOTHESIS ───────────────────────┐ │
│                                        │ │ [HYPO] citizenship_status may gate        │ │
│                                        │ │        missing field "veteran_id".        │ │
│                                        │ │ Candidate probe: "US Military Veteran"    │ │
│                                        │ └───────────────────────────────────────────┘ │
│                                        │                                               │
│  [ Submit Application ]                │ ┌─ EVENT STREAM ────────────────────────────┐ │
│                                        │ │ 09:41:01 [INIT]    Loaded DOM (8 nodes)   │ │
│                                        │ │ 09:41:02 [INSPECT] 2 goals unfulfilled    │ │
│                                        │ │ 09:41:02 [PLAN]    Generating probe plan  │ │
│                                        │ └───────────────────────────────────────────┘ │
│                                        │ [ Step (Space) ] [ Pause ] [ Take Control ]   │
└────────────────────────────────────────┴───────────────────────────────────────────────┘
```

---

## 3. Screen 3: The Discovery Moment (Probe, Delta, Inferred Rule)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [FormPilot]  grants.gov/apply/veteran-scholarship-2026   Status: [PROBING]      [Pause]│
├────────────────────────────────────────┬───────────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (60%)            │ AGENT WORKBENCH (40%)                         │
│                                        │                                               │
│  State Veteran Scholarship             │ ┌─ CONFIRMED BEHAVIORAL GRAPH (1) ──────────┐ │
│                                        │ │ ✔ citizenship=Veteran ─[REVEALS]─> veteran│ │
│  Applicant Full Name                   │ └───────────────────────────────────────────┘ │
│  [ Jane Doe                          ] │                                               │
│                                        │ ┌─ STATE DELTA INSPECTOR ───────────────────┐ │
│  Citizenship Status (PROBING...)       │ │ Target:   citizenship_status              │ │
│  [ US Military Veteran             ▼ ] │ │ Operator: selectOption                    │ │
│  ┌───────────────────────────────────┐ │ │ Value:    "US Military Veteran"           │ │
│  │ * Veteran Identification Number   │ │ │ Delta:    +1 visible input (#veteran_id)  │ │
│  │   [                             ] │ │ Status:   [ RESTORATION VERIFIED ✔ ]        │ │
│  └───────────────────────────────────┘ │ └───────────────────────────────────────────┘ │
│  (FLASH HIGHLIGHT: Newly Revealed)     │                                               │
│                                        │ ┌─ TOPOLOGICAL REPLANNING ──────────────────┐ │
│  State / Province                      │ │ Sequence calculated:                      │ │
│  [ Select State                    ▼ ] │ │ 1. selectOption(citizenship, Veteran)     │ │
│                                        │ │ 2. fillInput(veteran_id, "VET-8829-X")    │ │
│  [ Submit Application ]                │ └───────────────────────────────────────────┘ │
│                                        │                                               │
│                                        │ ┌─ EVENT STREAM ────────────────────────────┐ │
│                                        │ │ 09:41:03 [PROBE]   select(Veteran)        │ │
│                                        │ │ 09:41:04 [DELTA]   +1 input (#veteran_id) │ │
│                                        │ │ 09:41:04 [RESTORE] baseline verified      │ │
│                                        │ │ 09:41:05 [CONFIRM] Rule committed to DAG │ │
│                                        │ └───────────────────────────────────────────┘ │
│                                        │ [ Step (Space) ] [ Pause ] [ Take Control ]   │
└────────────────────────────────────────┴───────────────────────────────────────────────┘
```

---

## 4. Screen 4: Completion State

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [FormPilot]  grants.gov/apply/veteran-scholarship-2026   Status: [COMPLETE ✔]   [Reset]│
├────────────────────────────────────────┬───────────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (60%)            │ AGENT WORKBENCH (40%)                         │
│                                        │                                               │
│  State Veteran Scholarship             │ ┌─ EXECUTION COMPLETE ──────────────────────┐ │
│                                        │ │ ✔ Form successfully submitted             │ │
│  ┌───────────────────────────────────┐ │ │ Duration: 4.8s  | Steps: 7 | Probes: 2   │ │
│  │ Application Submission Confirmed! │ │ └───────────────────────────────────────────┘ │
│  │ Confirmation Code: GR-2026-99214  │ │                                               │
│  │ Received at: 2026-09-21 09:41:08  │ │ ┌─ LEARNED BEHAVIORAL MODEL (2 Rules) ────┐ │
│  └───────────────────────────────────┘ │ │ • citizenship=Veteran ─[REVEALS]─> veteran│ │
│                                        │ │ • citizenship=Veteran ─[REQUIRES]─>veteran│ │
│  Applicant Full Name                   │ └───────────────────────────────────────────┘ │
│  [ Jane Doe                          ] │                                               │
│                                        │ ┌─ AUDIT & TELEMETRY ATTESTATION ───────────┐ │
│  Citizenship Status                    │ │ Policy Invariants: 0 violations           │ │
│  [ US Military Veteran             ▼ ] │ │ State Restoration: 100% verified (2/2)    │ │
│                                        │ │ Cryptographic Log: SHA-256 (3a8f...92e1)  │ │
│  Veteran Identification Number         │ └───────────────────────────────────────────┘ │
│  [ VET-8829-X                        ] │                                               │
│                                        │ [ Export Session Audit ]  [ New Form Task ]   │
└────────────────────────────────────────┴───────────────────────────────────────────────┘
```

---

## 5. Screen 5: Blocked State (Capability Boundary Detected)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [FormPilot]  clearance.gov/sap-verify                    Status: [BLOCKED ⚠]    [Help] │
├────────────────────────────────────────┬───────────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (60%)            │ AGENT WORKBENCH (40%)                         │
│                                        │                                               │
│  Special Access Program Verification   │ ┌─ EXECUTION BLOCKED ───────────────────────┐ │
│                                        │ │ ⚠ Unresolved Goal: "security_token"       │ │
│  Officer Name:   [ Agent Miller      ] │ │ Cause: Order-2 Conjunctive Dependency     │ │
│  Badge Number:   [ BDG-9901          ] │ └───────────────────────────────────────────┘ │
│                                        │                                               │
│  Clearance Tier                        │ ┌─ DIAGNOSTIC EXPLANATION ──────────────────┐ │
│  [ Select Clearance                ▼ ] │ │ Single-variable atomic probing tested:    │ │
│                                        │ │ • clearance_tier alone (0 effect)         │ │
│  Jurisdiction                          │ │ • jurisdiction alone   (0 effect)         │ │
│  [ Select Jurisdiction             ▼ ] │ │ Both controls must be selected together.  │ │
│                                        │ └───────────────────────────────────────────┘ │
│  (Target field #security_token hidden) │                                               │
│                                        │ ┌─ HUMAN-IN-THE-LOOP ACTION REQUIRED ───────┐ │
│  [ Submit Verification ]               │ │ Select candidate options manually or      │ │
│                                        │ │ authorize combinatorial 2-factor probe.   │ │
│                                        │ │                                           │ │
│                                        │ │ [ Authorize 2-Factor Probe (Budget: 4) ]  │ │
│                                        │ │ [ Take Control (Manual Fill) ]            │ │
│                                        │ └───────────────────────────────────────────┘ │
└────────────────────────────────────────┴───────────────────────────────────────────────┘
```

---

## 6. Screen 6: Mobile Responsive View (Viewport + Bottom Sheet)

```
┌────────────────────────────────────────┐
│ FormPilot  grants.gov        ● PROBING │
├────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (100% Width)     │
│                                        │
│  State Veteran Scholarship             │
│                                        │
│  Applicant Full Name                   │
│  [ Jane Doe                          ] │
│                                        │
│  Citizenship Status                    │
│  [ US Military Veteran             ▼ ] │
│                                        │
│  * Veteran Identification Number       │
│  [ VET-8829-X                        ] │
│                                        │
├────────────────────────────────────────┤
│ ▲ PEEK DRAWER: citizenship -> veteran  │
├────────────────────────────────────────┤
│ [Graph]    [State Delta]    [Log]      │
│                                        │
│ CONFIRMED RULES (1)                    │
│ ✔ citizenship=Veteran                  │
│     └──[REVEALS]──> veteran_id         │
│                                        │
│ ACTIVE ACTION:                         │
│ FillInput(#veteran_id, "VET-8829-X")   │
│                                        │
│ [ Pause ]    [ Take Control ]          │
└────────────────────────────────────────┘
```
